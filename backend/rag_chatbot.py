import logging
import requests
from typing import List
from bs4 import BeautifulSoup  
import re
import unicodedata
import os
from langchain.schema import Document
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_openai import OpenAIEmbeddings
from langchain_openai import ChatOpenAI
from langchain.chains import RetrievalQA

logger = logging.getLogger(__name__)

# Tentativa de importação de bibliotecas opcionais para extração robusta
try:
    from readability import Document as ReadabilityDocument  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    ReadabilityDocument = None

try:
    from playwright.async_api import async_playwright  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    async_playwright = None

# =====================================================
# CONFIGURAÇÕES
# =====================================================

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 150
MAX_WEB_TEXT = 60000

# =====================================================
# EXTRAÇÃO DE TEXTO DE ARQUIVOS
# =====================================================

def extrair_texto_arquivo(file):
    file.file.seek(0)
    """
    Extrai texto de objetos UploadFile (FastAPI) suportando TXT, PDF e DOCX.
    """
    filename = file.filename.lower()
    try:
        if filename.endswith(".txt"):
            return file.file.read().decode("utf-8", errors="ignore")

        elif filename.endswith(".pdf"):
            import pdfplumber  # type: ignore[import-not-found]
            texto = ""
            # O pdfplumber pode ler diretamente do stream do arquivo
            with pdfplumber.open(file.file) as pdf:
                for page in pdf.pages:
                    texto += page.extract_text() or ""
            return texto

        elif filename.endswith(".docx"):
            from docx import Document as DocxDocument
            doc = DocxDocument(file.file)
            return "\n".join([p.text for p in doc.paragraphs])

        else:
            logger.warning(f"Formato de arquivo não suportado: {filename}")
            return ""

    except Exception as e:
        logger.error(f"Erro na leitura do arquivo {filename}: {e}")
        return ""


# =====================================================
# SCRAPER HTML E NORMALIZAÇÃO
# =====================================================

def _normalizar_texto(texto: str) -> str:
    if not texto:
        return ""
    # Remove marcações de página comuns em extrações de PDF/Doc
    texto = re.sub(r"--- PAGE \d+ ---", "", texto)
    texto = texto.replace("\\", " ")
    texto = unicodedata.normalize("NFKC", texto)
    return " ".join(texto.split()).strip()


def _extrair_texto_do_html(html: str) -> str:
    if not html:
        return ""

    # 1) Prioridade para Readability: foca no conteúdo central (artigo/texto principal)
    if ReadabilityDocument is not None:
        try:
            doc = ReadabilityDocument(html)
            article_html = doc.summary(html_partial=True) or ""
            if article_html:
                soup_article = BeautifulSoup(article_html, "html.parser")
                for tag in soup_article(["script", "style", "noscript"]):
                    tag.decompose()
                article_text = soup_article.get_text(separator=" ", strip=True)
                article_text = _normalizar_texto(article_text)
                if len(article_text) >= 400:
                    return article_text[:MAX_WEB_TEXT]
        except Exception:
            pass

    # 2) Fallback: Parser HTML clássico (BeautifulSoup)
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    # Tenta encontrar tags de conteúdo semântico primeiro
    main = soup.find("main") or soup.find("article") or soup.body or soup
    main_text = _normalizar_texto(main.get_text(separator=" ", strip=True))
    full_text = _normalizar_texto(soup.get_text(separator=" ", strip=True))

    # Se o texto da tag main for substancial, utiliza ele, caso contrário usa o full_text
    if len(main_text) >= max(400, int(len(full_text) * 0.5)):
        return main_text[:MAX_WEB_TEXT]
    return full_text[:MAX_WEB_TEXT]


async def _fetch_html_playwright(url: str, timeout_s: int = 25) -> str:
    """Extração via browser headless para sites com renderização pesada em JS."""
    if async_playwright is None:
        return ""
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(url, wait_until="networkidle", timeout=timeout_s * 1000)
            html = await page.content()
            await browser.close()
            return html or ""
    except Exception as e:
        logger.warning(f"Erro Playwright para {url}: {e}")
        return ""


async def extrair_texto_html(url: str):
    """Tenta extrair texto via request simples e faz fallback para Playwright se necessário."""
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AuditorPrivacidade/1.0"}
        r = requests.get(url, headers=headers, timeout=20)
        r.raise_for_status()
        html = r.text or ""

        text = _extrair_texto_do_html(html)

        # Fallback para JS se o conteúdo extraído for muito curto
        if len(text) < 900:
            html_js = await _fetch_html_playwright(url)
            if html_js:
                text_js = _extrair_texto_do_html(html_js)
                if len(text_js) > len(text):
                    text = text_js

        return text[:MAX_WEB_TEXT]

    except Exception as e:
        logger.warning(f"Erro ao fazer scraping da URL {url}: {e}")
        return ""


# =====================================================
# CRAWLER E PROCESSAMENTO DE DOCUMENTOS
# =====================================================

async def carregar_fontes_web_paginadas(fontes: List[str], max_paginas=3):
    documentos = []
    urls_vistas = set()

    for url in fontes[:max_paginas]:
        if not url or url in urls_vistas:
            continue
        urls_vistas.add(url)
        texto = await extrair_texto_html(url)

        if texto and len(texto) > 120:
            documentos.append(
                Document(page_content=texto, metadata={"source": url})
            )
    return documentos


def dividir_textos(textos: List[str]):
    """Divide strings de texto em chunks menores para o RAG."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP
    )
    docs = []
    for t in textos:
        if not t:
            continue
        partes = splitter.split_text(t)
        for p in partes:
            docs.append(Document(page_content=p))
    return docs


# =====================================================
# CRIAÇÃO E CONSULTA DO RAG
# =====================================================

def criar_chatbot(fontes=None, textos_arquivos=None):
    """Cria a cadeia RetrievalQA baseada nos textos fornecidos."""
    try:
        textos = []
        if textos_arquivos:
            textos.extend(textos_arquivos)

        if not textos:
            logger.warning("Nenhum texto fornecido para criar o RAG")
            return None

        docs = dividir_textos(textos)
        logger.info(f"Criando RAG com {len(docs)} chunks")

        embeddings = OpenAIEmbeddings(
            openai_api_base="https://proxy.dta.totvs.ai/v1", # URL do Proxy TOTVS
            openai_api_key=os.getenv("OPENAI_API_KEY"),      # Seu token
            check_embedding_ctx_length=False
        )
        vectorstore = FAISS.from_documents(docs, embeddings)
        
        retriever = vectorstore.as_retriever(search_kwargs={"k": 15})
        llm = ChatOpenAI(model="gpt-4o-mini",
            temperature=0,
            openai_api_base="https://proxy.dta.totvs.ai/v1")

        chain = RetrievalQA.from_chain_type(
            llm=llm,
            retriever=retriever
        )
        return chain

    except Exception as e:
        logger.error(f"Erro na criação do RAG: {e}")
        return None


def recuperar_contexto_relevante(chain, pergunta, k=5):
    """Recupera os trechos mais relevantes do banco vetorial para uma pergunta."""
    try:
        docs = chain.retriever.get_relevant_documents(pergunta)
        textos = [doc.page_content for doc in docs[:k]]
        return "\n\n".join(textos)
    except Exception as e:
        logger.warning(f"Erro na recuperação de contexto: {e}")
        return ""


def gerar_contexto_para_relatorio(chain):
    """Realiza uma série de perguntas automáticas para consolidar o contexto do relatório."""
    perguntas_base = [
        "qual é a empresa fornecedora da solução",
        "quais dados pessoais são coletados",
        "qual a finalidade do tratamento de dados",
        "onde os dados são armazenados",
        "existem subprocessadores ou terceiros",
        "quais medidas de segurança são usadas",
        "há uso de inteligência artificial",
        "há transferência internacional de dados",
        "qual a política de retenção de dados",
        "quais direitos do titular são mencionados"
    ]

    blocos = []
    for pergunta in perguntas_base:
        ctx = recuperar_contexto_relevante(chain, pergunta, k=3)
        if ctx:
            blocos.append(ctx)

    contexto_final = "\n\n".join(blocos)
    return contexto_final[:15000]  # Limita para não estourar o prompt


def responder_qa_chain(chain, pergunta):
    """Executa uma pergunta direta contra a cadeia RAG."""
    try:
        resp = chain.invoke({"query": pergunta})

        # Tratamento de compatibilidade para diferentes versões do LangChain
        if "result" in resp:
            resposta = resp["result"]
        elif "answer" in resp:
            resposta = resp["answer"]
        else:
            resposta = str(resp)

        return {"resposta": resposta}

    except Exception as e:
        logger.error(f"Erro na QA chain: {e}")
        return {"resposta": "Erro ao consultar o conhecimento base."}
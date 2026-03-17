import io
import logging
import docx
import fitz  # PyMuPDF
import httpx
import re 
import unicodedata

try:
    from bs4 import BeautifulSoup  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    BeautifulSoup = None

try:
    from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    sync_playwright = None

try:
    from readability import Document as ReadabilityDocument  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    ReadabilityDocument = None

from langchain_community.document_loaders import WebBaseLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import FAISS
from langchain.chains import RetrievalQA
from langchain_core.documents import Document
from langchain.prompts import PromptTemplate
from urllib.parse import urljoin, urlparse

from config import OPENAI_API_KEY, USE_PROXY, logger

# ==========================================
# FUNÇÕES DE LIMPEZA E EXTRAÇÃO
# ==========================================

def limpar_texto_para_ia(texto_bruto: str) -> str:
    """
    Remove ruídos como '--- PAGE X ---' e '' para padronizar
    a entrada da IA, garantindo resultados iguais para PDF e Web.
    """
    if not texto_bruto:
        return ""

    # 1. Remove marcadores de página (ex: --- PAGE 1 ---)
    texto = re.sub(r'--- PAGE \d+ ---', '', texto_bruto)

    # 2. Remove marcadores de fonte específicos do parser (ex: "\")
    texto = re.sub(r'\\', '', texto)

    # 3. Normaliza caracteres Unicode (limpa acentos e símbolos)
    texto = unicodedata.normalize('NFKC', texto)

    # 4. Transforma em fluxo contínuo para evitar quebras no meio de frases importantes
    texto = " ".join(texto.split())

    return texto.strip()

def extrair_texto_arquivo(arquivo):
    """Lê o arquivo, extrai o texto por formato e aplica a limpeza final."""
    try:
        filename = arquivo.filename.lower()
        logger.info(f"📂 Processando arquivo: {filename}")

        # Garante a leitura dos bytes independente do estado do buffer
        try:
            arquivo.file.seek(0)
            content = arquivo.file.read()
        except Exception:
            arquivo.seek(0)
            content = arquivo.read()

        texto_extraido = ""
        if filename.endswith(".pdf"):
            texto_extraido = extrair_pdf(content)
        elif filename.endswith(".docx"):
            texto_extraido = extrair_docx(content)
        elif filename.endswith(".txt"):
            texto_extraido = content.decode("utf-8", errors="ignore")
        else:
            logger.warning(f"⚠️ Formato não suportado: {filename}")
            return ""

        # Aplicação da limpeza automática para converter em texto puro
        texto_limpo = limpar_texto_para_ia(texto_extraido)

        if not texto_limpo or len(texto_limpo) < 50:
            logger.error(f"🚨 Texto de {filename} insuficiente ou vazio.")
            return ""

        logger.info(f"✅ SUCESSO: {len(texto_limpo)} caracteres normalizados.")
        return texto_limpo

    except Exception as e:
        logger.error(f"❌ Erro fatal na extração: {e}")
        return ""

def extrair_pdf(content_bytes):
    texto = ""
    try:
        with fitz.open(stream=content_bytes, filetype="pdf") as doc:
            for page in doc:
                texto += page.get_text() + "\n"
    except Exception as e:
        logger.error(f"Erro PyMuPDF: {e}")
    return texto

def extrair_docx(content_bytes):
    full_text = []
    try:
        doc = docx.Document(io.BytesIO(content_bytes))
        for para in doc.paragraphs:
            if para.text.strip():
                full_text.append(para.text)
        for table in doc.tables:
            for row in table.rows:
                row_data = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_data:
                    full_text.append(" | ".join(row_data))
    except Exception as e:
        logger.error(f"Erro python-docx: {e}")
    return "\n".join(full_text)

# ==========================================
# EXTRAÇÃO WEB (com paginação)
# ==========================================

def _html_para_texto(html: str) -> str:
    if not html:
        return ""

    # 1) Melhor sinal: extrai "conteúdo principal" (remove navegação/rodapés)
    if ReadabilityDocument is not None and BeautifulSoup is not None:
        try:
            doc = ReadabilityDocument(html)
            main_html = doc.summary(html_partial=True) or ""
            soup_main = BeautifulSoup(main_html, "html.parser")
            for tag in soup_main(["script", "style", "noscript"]):
                tag.decompose()
            main_txt = soup_main.get_text(separator="\n", strip=True)

            # Se Readability falhar/der muito curto, cai no parser geral abaixo
            if len(main_txt) >= 200:
                return main_txt
        except Exception:
            pass

    if BeautifulSoup is None:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    full = soup.get_text(separator="\n", strip=True)

    # Tenta privilegiar a área principal quando existir, mas sem perder conteúdo
    main = soup.find("main") or soup.find("article") or soup.body
    main_txt = main.get_text(separator="\n", strip=True) if main else ""

    # Se o "main" estiver curto demais (sites com layout estranho), usa o full
    if len(main_txt) < 0.6 * len(full):
        return full
    return main_txt


def _fetch_html_playwright(url: str, timeout_s: float) -> str:
    if sync_playwright is None:
        return ""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(url, wait_until="networkidle", timeout=int(timeout_s * 1000))
            html = page.content()
            browser.close()
            return html or ""
    except Exception as e:
        logger.error(f"Erro Playwright ao carregar {url}: {e}")
        return ""


def _extrair_proximo_link(html: str, base_url: str) -> str | None:
    if BeautifulSoup is None:
        return None
    soup = BeautifulSoup(html, "html.parser")

    # 1) Padrão HTML de paginação
    link = soup.find("link", attrs={"rel": lambda v: v and "next" in (v if isinstance(v, list) else [v])})
    if link and link.get("href"):
        return urljoin(base_url, link["href"])

    # 2) Padrões comuns em <a>
    candidatos = []
    for a in soup.find_all("a", href=True):
        txt = (a.get_text(" ", strip=True) or "").lower()
        rel = a.get("rel") or []
        rel_list = rel if isinstance(rel, list) else [rel]
        if any(r.lower() == "next" for r in rel_list):
            candidatos.append(a["href"])
            continue
        if txt in {"next", "próximo", "proximo", "seguinte"}:
            candidatos.append(a["href"])
            continue
        if ("next" in txt) or ("próxim" in txt) or ("seguinte" in txt):
            candidatos.append(a["href"])

    for href in candidatos:
        prox = urljoin(base_url, href)
        if prox and prox != base_url:
            return prox

    return None


def carregar_fontes_web_paginadas(
    fontes: list[str],
    *,
    max_paginas_por_fonte: int = 10,
    timeout_s: float = 30.0,
    min_chars_por_pagina: int = 800,
) -> list[Document]:
    """
    Carrega conteúdo web e segue paginação (rel=next / "próximo"/"next") com limites.
    Retorna 1 Document por página encontrada.
    """
    if not fontes:
        return []

    if BeautifulSoup is None:
        # Fallback: mantém compatibilidade mesmo sem bs4 instalado (sem paginação)
        try:
            loader = WebBaseLoader(fontes)
            web_docs = loader.load()
            for d in web_docs:
                d.page_content = limpar_texto_para_ia(d.page_content)
            return web_docs
        except Exception as e:
            logger.error(f"Erro WebBaseLoader (fallback): {e}")
            return []

    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) rag-chatbot/1.0",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    docs: list[Document] = []
    with httpx.Client(headers=headers, follow_redirects=True, timeout=timeout_s, verify=False) as client:
        for url_inicial in fontes:
            visitadas: set[str] = set()
            url_atual = url_inicial

            for _ in range(max_paginas_por_fonte):
                if not url_atual or url_atual in visitadas:
                    break

                visitadas.add(url_atual)
                try:
                    resp = client.get(url_atual)
                    resp.raise_for_status()
                except Exception as e:
                    logger.error(f"Erro ao carregar URL {url_atual}: {e}")
                    break

                content_type = (resp.headers.get("content-type") or "").lower()
                if "application/pdf" in content_type or urlparse(url_atual).path.lower().endswith(".pdf"):
                    try:
                        texto_pdf = extrair_pdf(resp.content)
                        texto_pdf = limpar_texto_para_ia(texto_pdf)
                        if texto_pdf and len(texto_pdf) > 50:
                            docs.append(Document(page_content=texto_pdf, metadata={"source": url_inicial, "page_url": url_atual}))
                    except Exception as e:
                        logger.error(f"Erro ao extrair PDF da URL {url_atual}: {e}")
                    break

                html = resp.text or ""
                texto = limpar_texto_para_ia(_html_para_texto(html))

                # Fallback para páginas com muito conteúdo renderizado via JS
                if len(texto) < min_chars_por_pagina:
                    html_dyn = _fetch_html_playwright(url_atual, timeout_s=timeout_s)
                    if html_dyn:
                        texto_dyn = limpar_texto_para_ia(_html_para_texto(html_dyn))
                        if len(texto_dyn) > len(texto):
                            texto = texto_dyn

                if texto and len(texto) > 50:
                    docs.append(Document(page_content=texto, metadata={"source": url_inicial, "page_url": url_atual}))

                prox = _extrair_proximo_link(html, url_atual)
                url_atual = prox

    return docs

# ==========================================
# RAG E CONFIGURAÇÕES DE IA
# ==========================================

def get_proxy_base_url():
    return "https://proxy.dta.totvs.ai/v1" if USE_PROXY else None

def criar_chatbot(fontes: list[str], textos_arquivos: list[str]):
    docs = []
    
    # Processamento de fontes Web
    if fontes:
        try:
            web_docs = carregar_fontes_web_paginadas(fontes)
            docs.extend(web_docs)
        except Exception as e:
            logger.error(f"Erro ao carregar fontes web paginadas: {e}")

    # Processamento de textos de arquivos (já limpos na extração)
    for texto in textos_arquivos:
        if texto and len(texto.strip()) > 50:
            docs.append(Document(page_content=texto))

    if not docs:
        return None

    # Divisão do texto em pedaços menores para busca precisa
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
    chunks = splitter.split_documents(docs)
    
    base_url = get_proxy_base_url()
    http_client = httpx.Client(verify=False)

    embeddings = OpenAIEmbeddings(
        model="text-embedding-3-large",
        openai_api_key=OPENAI_API_KEY,
        openai_api_base=base_url,
        http_client=http_client,
        check_embedding_ctx_length=False
    )

    try:
        vectorstore = FAISS.from_documents(chunks, embeddings)
        retriever = vectorstore.as_retriever(search_kwargs={"k": 5})
    except Exception as e:
        logger.error(f"Erro VectorStore: {e}")
        return None

    prompt_template = """Você é um assistente de auditoria de privacidade.
Use apenas o contexto abaixo para responder. Se a informação não estiver no contexto diga que não encontrou.

Contexto:
{context}

Pergunta:
{question}

Resposta:"""

    prompt = PromptTemplate(template=prompt_template, input_variables=["context", "question"])

    llm = ChatOpenAI(
        temperature=0.0,
        model_name="gpt-4o", 
        openai_api_key=OPENAI_API_KEY,
        openai_api_base=base_url,
        http_client=http_client,
        max_retries=2,
        request_timeout=60.0
    )

    return RetrievalQA.from_chain_type(
        llm=llm,
        retriever=retriever,
        chain_type="stuff",
        chain_type_kwargs={"prompt": prompt},
        return_source_documents=True
    )

def responder_qa_chain(qa_chain, pergunta: str):
    """Executa a pergunta no motor RAG e retorna a resposta formatada."""
    try:
        resultado = qa_chain.invoke({"query": pergunta})
        return {
            "resposta": resultado.get("result"),
            "fontes": []
        }
    except Exception as e:
        logger.error(f"Erro RAG: {e}")
        return {
            "resposta": "Erro ao processar a pergunta no contexto fornecido.",
            "fontes": []
        }
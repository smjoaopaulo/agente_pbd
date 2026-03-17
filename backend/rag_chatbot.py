import io
import logging
import docx
import fitz  # PyMuPDF
import httpx
import re 
import unicodedata

try:
    from bs4 import BeautifulSoup, SoupStrainer  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    BeautifulSoup = None
    SoupStrainer = None

try:
    from playwright.async_api import async_playwright # <--- Mudar para async_api
except Exception:
    async_playwright = None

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
    Remove ruídos específicos de parsers (tags de fonte e página) 
    e normaliza o texto para garantir paridade entre PDF e Web.
    """
    if not texto_bruto:
        return ""

    # 1. Remove marcadores de página (ex: --- PAGE 1 ---)
    texto = re.sub(r'--- PAGE \d+ ---', '', texto_bruto)

    # 2. CORREÇÃO: Remove marcadores de fonte (ex: ) 
    # Essencial para unificar a leitura da Salesbud entre PDF e Link
    texto = re.sub(r'\\', '', texto)

    # 3. Remove barras invertidas literais de forma segura (sem quebrar a regex)
    texto = texto.replace('\\', '')

    # 4. Normaliza caracteres Unicode (Ex: transforma 'nº' e símbolos legais em texto limpo)
    texto = unicodedata.normalize('NFKC', texto)

    # 5. Transforma em fluxo contínuo para evitar quebras no meio de termos técnicos
    texto = " ".join(texto.split())

    return texto.strip()

def extrair_texto_arquivo(arquivo):
    try:
        filename = arquivo.filename.lower()
        logger.info(f"📂 Processando arquivo: {filename}")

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
            return ""

        return limpar_texto_para_ia(texto_extraido)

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
# EXTRAÇÃO WEB AVANÇADA
# ==========================================

async def _fetch_html_playwright(url: str, timeout_s: float = 30) -> str:
    """Carrega o HTML renderizado via JavaScript usando a API assíncrona."""
    if async_playwright is None:
        return ""
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            # O wait_until="networkidle" garante que o JS da Salesbud termine de carregar
            await page.goto(url, wait_until="networkidle", timeout=int(timeout_s * 1000))
            
            # Pequena espera extra de segurança para renderização de texto legal
            await page.wait_for_timeout(2000) 
            
            html = await page.content()
            await browser.close()
            return html or ""
    except Exception as e:
        logger.error(f"Erro Playwright: {e}")
        return ""

async def carregar_fontes_web_paginadas(fontes: list[str]) -> list[Document]:
    docs = []
    for url in fontes:
        logger.info(f"🌐 Extraindo conteúdo dinâmico de: {url}")
        
        # Agora usamos 'await'
        html = await _fetch_html_playwright(url)
        
        if html and BeautifulSoup:
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            
            main_content = soup.find("main") or soup.find("article") or soup.body
            texto_puro = main_content.get_text(separator=" ", strip=True) if main_content else ""
            
            texto_limpo = limpar_texto_para_ia(texto_puro)
            if len(texto_limpo) > 100:
                docs.append(Document(page_content=texto_limpo, metadata={"source": url}))
                
    return docs

# ==========================================
# MOTOR RAG
# ==========================================

def get_proxy_base_url():
    return "https://proxy.dta.totvs.ai/v1" if USE_PROXY else None

def criar_chatbot(fontes: list[str], textos_arquivos: list[str]):
    docs = []
    
    if fontes:
        docs.extend(carregar_fontes_web_paginadas(fontes))

    for texto in textos_arquivos:
        if texto and len(texto.strip()) > 50:
            docs.append(Document(page_content=limpar_texto_para_ia(texto)))

    if not docs:
        return None

    # AJUSTE: Aumentamos o chunk_size para não quebrar tabelas de subprocessadores
    splitter = RecursiveCharacterTextSplitter(chunk_size=1500, chunk_overlap=200)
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
        # Cria o banco de dados vetorial (Apenas uma vez)
        # O embeddings já contém o http_client necessário para o proxy TOTVS
        vectorstore = FAISS.from_documents(chunks, embeddings)
        
        # Define o recuperador (retriever) para buscar os 5 pedaços mais relevantes
        retriever = vectorstore.as_retriever(search_kwargs={"k": 5})
        
    except Exception as e:
        logger.error(f"Erro VectorStore: {e}")
        return None

    prompt_template = """Você é um assistente sênior de auditoria de privacidade.
Use EXCLUSIVAMENTE o contexto abaixo para responder. Se a informação não estiver lá, diga explicitamente que não identificou na documentação.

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
        request_timeout=90.0
    )

    return RetrievalQA.from_chain_type(
        llm=llm,
        retriever=retriever,
        chain_type="stuff",
        chain_type_kwargs={"prompt": prompt},
        return_source_documents=True
    )

def responder_qa_chain(qa_chain, pergunta: str):
    try:
        resultado = qa_chain.invoke({"query": pergunta})
        return {"resposta": resultado.get("result"), "fontes": []}
    except Exception as e:
        logger.error(f"Erro RAG: {e}")
        return {"resposta": "Erro ao processar a pergunta.", "fontes": []}
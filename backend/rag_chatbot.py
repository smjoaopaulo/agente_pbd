import io
import logging
import docx
import fitz
import httpx
import re
import unicodedata
import asyncio

from urllib.parse import urljoin, urlparse

try:
    from bs4 import BeautifulSoup
except Exception:
    BeautifulSoup = None

try:
    from playwright.async_api import async_playwright
except Exception:
    async_playwright = None


from langchain_community.document_loaders import WebBaseLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import FAISS
from langchain.chains import RetrievalQA
from langchain_core.documents import Document
from langchain.prompts import PromptTemplate

from config import OPENAI_API_KEY, USE_PROXY, logger


# ==========================================
# LIMPEZA DE TEXTO
# ==========================================

def limpar_texto_para_ia(texto_bruto: str) -> str:
    """
    Normaliza o texto removendo ruídos comuns de PDFs e páginas web.
    """

    if not texto_bruto:
        return ""

    texto = re.sub(r'--- PAGE \d+ ---', '', texto_bruto)

    texto = texto.replace("\\", "")

    texto = unicodedata.normalize("NFKC", texto)

    texto = " ".join(texto.split())

    return texto.strip()


# ==========================================
# EXTRAÇÃO DE ARQUIVOS
# ==========================================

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

        logger.error(f"Erro extração: {e}")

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

        logger.error(f"Erro DOCX: {e}")

    return "\n".join(full_text)


# ==========================================
# WEB SCRAPING INTELIGENTE
# ==========================================

async def baixar_html(url: str) -> str:
    """
    Primeiro tenta carregar via httpx.
    Se não funcionar usa Playwright.
    """

    try:

        async with httpx.AsyncClient(timeout=20, verify=False) as client:

            r = await client.get(url)

            if r.status_code == 200 and len(r.text) > 800:

                return r.text

    except Exception:
        pass

    return await _fetch_html_playwright(url)


async def _fetch_html_playwright(url: str):

    if async_playwright is None:
        return ""

    try:

        async with async_playwright() as p:

            browser = await p.chromium.launch(headless=True)

            page = await browser.new_page()

            await page.goto(url, wait_until="networkidle", timeout=30000)

            await page.wait_for_timeout(2000)

            html = await page.content()

            await browser.close()

            return html

    except Exception as e:

        logger.error(f"Erro Playwright: {e}")

        return ""


def extrair_texto_semantico(soup):

    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):

        tag.decompose()

    main = soup.find("main") or soup.find("article") or soup.body

    elementos = main.find_all(["h1", "h2", "h3", "p", "li"]) if main else []

    textos = []

    for el in elementos:

        t = el.get_text(strip=True)

        if len(t) > 20:
            textos.append(t)

    return "\n".join(textos)


def extrair_links_internos(soup, base_url):

    links = set()

    base = urlparse(base_url)

    for a in soup.find_all("a", href=True):

        href = urljoin(base_url, a["href"])

        parsed = urlparse(href)

        if parsed.netloc == base.netloc:

            if any(ext in href for ext in [".pdf", ".jpg", ".png", ".zip"]):
                continue

            links.add(href.split("#")[0])

    return list(links)


async def carregar_fontes_web_paginadas(fontes: list[str], max_paginas: int = 10):

    visitados = set()

    fila = list(fontes)

    docs = []

    while fila and len(visitados) < max_paginas:

        url = fila.pop(0)

        if url in visitados:
            continue

        visitados.add(url)

        logger.info(f"🌐 Crawling: {url}")

        html = await baixar_html(url)

        if not html:
            continue

        soup = BeautifulSoup(html, "html.parser")

        texto = extrair_texto_semantico(soup)

        texto_limpo = limpar_texto_para_ia(texto)

        if len(texto_limpo) > 120:

            docs.append(

                Document(
                    page_content=texto_limpo,
                    metadata={"source": url, "tipo": "web"}
                )

            )

        novos_links = extrair_links_internos(soup, url)

        for link in novos_links:

            if link not in visitados and link not in fila:

                fila.append(link)

    return docs


# ==========================================
# MOTOR RAG
# ==========================================

def get_proxy_base_url():

    return "https://proxy.dta.totvs.ai/v1" if USE_PROXY else None


def criar_chatbot(fontes: list[str], textos_arquivos: list[str]):

    docs = []

    if fontes:

        docs.extend(asyncio.run(carregar_fontes_web_paginadas(fontes)))

    for texto in textos_arquivos:

        if texto and len(texto.strip()) > 50:

            docs.append(

                Document(
                    page_content=limpar_texto_para_ia(texto),
                    metadata={"tipo": "arquivo"}
                )

            )

    if not docs:

        return None


    splitter = RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=120
    )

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


    vectorstore = FAISS.from_documents(chunks, embeddings)

    retriever = vectorstore.as_retriever(search_kwargs={"k": 5})


    prompt_template = """
Você é um assistente sênior de auditoria de privacidade.

Use EXCLUSIVAMENTE o contexto abaixo para responder.

Se a informação não estiver no contexto diga explicitamente que não encontrou.

Contexto:
{context}

Pergunta:
{question}

Resposta:
"""


    prompt = PromptTemplate(
        template=prompt_template,
        input_variables=["context", "question"]
    )


    llm = ChatOpenAI(
        temperature=0,
        model_name="gpt-4o",
        openai_api_key=OPENAI_API_KEY,
        openai_api_base=base_url,
        http_client=http_client,
        request_timeout=90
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

        return {
            "resposta": resultado.get("result"),
            "fontes": []
        }

    except Exception as e:

        logger.error(f"Erro RAG: {e}")

        return {
            "resposta": "Erro ao processar a pergunta.",
            "fontes": []
        }
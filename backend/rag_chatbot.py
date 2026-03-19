import logging
import requests
from typing import List
from bs4 import BeautifulSoup

from langchain.schema import Document
from langchain.text_splitter import RecursiveCharacterTextSplitter

from langchain_community.vectorstores import FAISS

from langchain_openai import OpenAIEmbeddings
from langchain_openai import ChatOpenAI

from langchain.chains import RetrievalQA

logger = logging.getLogger(__name__)

# =====================================================
# CONFIGURAÇÕES
# =====================================================

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 150
MAX_WEB_TEXT = 20000

# =====================================================
# EXTRAÇÃO DE TEXTO DE ARQUIVOS
# =====================================================

def extrair_texto_arquivo(file):

    filename = file.filename.lower()

    try:

        if filename.endswith(".txt"):

            return file.file.read().decode("utf-8", errors="ignore")

        elif filename.endswith(".pdf"):

            import pdfplumber

            texto = ""

            with pdfplumber.open(file.file) as pdf:

                for page in pdf.pages:

                    texto += page.extract_text() or ""

            return texto

        elif filename.endswith(".docx"):

            from docx import Document as DocxDocument

            doc = DocxDocument(file.file)

            return "\n".join([p.text for p in doc.paragraphs])

        else:

            return ""

    except Exception as e:

        logger.error(f"Erro leitura arquivo: {e}")

        return ""


# =====================================================
# SCRAPER HTML
# =====================================================

def extrair_texto_html(url):

    try:

        headers = {
            "User-Agent": "Mozilla/5.0"
        }

        r = requests.get(url, headers=headers, timeout=15)

        soup = BeautifulSoup(r.text, "html.parser")

        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()

        text = soup.get_text(separator=" ")

        text = " ".join(text.split())

        return text[:MAX_WEB_TEXT]

    except Exception as e:

        logger.warning(f"Erro scraping {url}: {e}")

        return ""


# =====================================================
# CRAWLER WEB
# =====================================================

async def carregar_fontes_web_paginadas(fontes: List[str], max_paginas=3):

    documentos = []

    for url in fontes[:max_paginas]:

        texto = extrair_texto_html(url)

        if texto:

            documentos.append(
                Document(
                    page_content=texto,
                    metadata={"source": url}
                )
            )

    return documentos


# =====================================================
# SPLIT DE TEXTOS
# =====================================================

def dividir_textos(textos):

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP
    )

    docs = []

    for t in textos:

        partes = splitter.split_text(t)

        for p in partes:

            docs.append(Document(page_content=p))

    return docs


# =====================================================
# CRIAÇÃO DO RAG
# =====================================================

def criar_chatbot(fontes=None, textos_arquivos=None):

    try:

        textos = []

        if textos_arquivos:
            textos.extend(textos_arquivos)

        if not textos:
            logger.warning("Nenhum texto fornecido para criar RAG")
            return None

        docs = dividir_textos(textos)

        logger.info(f"Criando RAG com {len(docs)} chunks")

        embeddings = OpenAIEmbeddings()

        vectorstore = FAISS.from_documents(
            docs,
            embeddings
        )

        retriever = vectorstore.as_retriever(
            search_kwargs={"k": 5}
        )

        llm = ChatOpenAI(
            model="gpt-4o-mini",
            temperature=0
        )

        chain = RetrievalQA.from_chain_type(
            llm=llm,
            retriever=retriever
        )

        return chain

    except Exception as e:

        logger.error(f"Erro criação RAG: {e}")

        return None


# =====================================================
# RECUPERAÇÃO DE CONTEXTO RELEVANTE
# =====================================================

def recuperar_contexto_relevante(chain, pergunta, k=5):

    try:

        docs = chain.retriever.get_relevant_documents(pergunta)

        textos = []

        for doc in docs[:k]:

            textos.append(doc.page_content)

        return "\n\n".join(textos)

    except Exception as e:

        logger.warning(f"Erro recuperação contexto: {e}")

        return ""


# =====================================================
# CONTEXTO INTELIGENTE PARA RELATÓRIO
# =====================================================

def gerar_contexto_para_relatorio(chain):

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

    return contexto_final[:15000]


# =====================================================
# PERGUNTA DIRETA AO RAG
# =====================================================

def responder_qa_chain(chain, pergunta):

    try:

        resp = chain.invoke(
            {"query": pergunta}
        )

        # compatibilidade com versões diferentes
        if "result" in resp:

            resposta = resp["result"]

        elif "answer" in resp:

            resposta = resp["answer"]

        else:

            resposta = str(resp)

        return {
            "resposta": resposta
        }

    except Exception as e:

        logger.error(f"Erro QA chain: {e}")

        return {
            "resposta": "Erro ao consultar conhecimento."
        }
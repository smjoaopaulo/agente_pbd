import io
import logging
import docx
import fitz  # PyMuPDF
import httpx

from langchain_community.document_loaders import WebBaseLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import FAISS
from langchain.chains import RetrievalQA
from langchain_core.documents import Document
from langchain.prompts import PromptTemplate

from config import OPENAI_API_KEY, USE_PROXY, logger


# ==========================================
# FUNÇÕES DE EXTRAÇÃO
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

        logger.info(f"💾 Tamanho do arquivo lido: {len(content)} bytes")

        texto_final = ""

        if filename.endswith(".pdf"):
            texto_final = extrair_pdf(content)

        elif filename.endswith(".docx"):
            texto_final = extrair_docx(content)

        elif filename.endswith(".txt"):
            texto_final = content.decode("utf-8", errors="ignore")

        else:
            return ""

        texto_limpo = " ".join(texto_final.split())

        if not texto_limpo or len(texto_limpo) < 50:
            logger.error(
                f"🚨 ALERTA CRÍTICO: O texto extraído de {filename} está vazio ou muito curto!"
            )
            return ""

        logger.info(f"✅ SUCESSO: Extraídos {len(texto_limpo)} caracteres.")
        logger.info(f"👀 INÍCIO DO TEXTO: {texto_limpo[:300]}...")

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

                row_data = []

                for cell in row.cells:

                    if cell.text.strip():
                        row_data.append(cell.text.strip())

                if row_data:
                    full_text.append(" | ".join(row_data))

        for section in doc.sections:

            for header in [
                section.header,
                section.first_page_header,
                section.even_page_header,
            ]:

                if header:

                    for para in header.paragraphs:

                        if para.text.strip():
                            full_text.append(para.text)

            for footer in [
                section.footer,
                section.first_page_footer,
                section.even_page_footer,
            ]:

                if footer:

                    for para in footer.paragraphs:

                        if para.text.strip():
                            full_text.append(para.text)

    except Exception as e:
        logger.error(f"Erro python-docx: {e}")

    return "\n".join(full_text)


# ==========================================
# RAG
# ==========================================

def get_proxy_base_url():

    if USE_PROXY:
        return "https://proxy.dta.totvs.ai/v1"

    return None


def criar_chatbot(fontes: list[str], textos_arquivos: list[str]):

    docs = []

    if fontes:

        try:
            loader = WebBaseLoader(fontes)
            docs += loader.load()

        except Exception as e:
            logger.error(f"Erro WebBaseLoader: {e}")

    for texto in textos_arquivos:

        if texto and len(texto.strip()) > 50:
            docs.append(Document(page_content=texto))

    if not docs:
        return None

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=100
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

    try:

        vectorstore = FAISS.from_documents(chunks, embeddings)

        retriever = vectorstore.as_retriever(search_kwargs={"k": 5})

    except Exception as e:
        logger.error(f"Erro VectorStore: {e}")
        return None

    prompt_template = """
Você é um assistente de auditoria de privacidade.

Use apenas o contexto abaixo para responder.

Se a informação não estiver no contexto diga que não encontrou.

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
        temperature=0.0,
        model_name="gpt-4o", 
        openai_api_key=OPENAI_API_KEY,
        openai_api_base=base_url,
        http_client=http_client,
        max_retries=2,
        request_timeout=60.0 # Adicionado para evitar que o chat 'trave' eternamente
    )

    qa_chain = RetrievalQA.from_chain_type(

        llm=llm,
        retriever=retriever,
        chain_type="stuff",
        chain_type_kwargs={"prompt": prompt},
        return_source_documents=True
    )

    return qa_chain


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
            "resposta": "Erro ao processar.",
            "fontes": []
        }
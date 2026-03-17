import io
import logging
import docx
import fitz  # PyMuPDF
import httpx
import re 
import unicodedata

from langchain_community.document_loaders import WebBaseLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import FAISS
from langchain.chains import RetrievalQA
from langchain_core.documents import Document
from langchain.prompts import PromptTemplate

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
# RAG E CONFIGURAÇÕES DE IA
# ==========================================

def get_proxy_base_url():
    return "https://proxy.dta.totvs.ai/v1" if USE_PROXY else None

def criar_chatbot(fontes: list[str], textos_arquivos: list[str]):
    docs = []
    
    # Processamento de fontes Web
    if fontes:
        try:
            loader = WebBaseLoader(fontes)
            web_docs = loader.load()
            # Limpa o texto vindo da web para manter o padrão
            for d in web_docs:
                d.page_content = limpar_texto_para_ia(d.page_content)
                docs.append(d)
        except Exception as e:
            logger.error(f"Erro WebBaseLoader: {e}")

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
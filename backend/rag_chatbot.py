from langchain_community.document_loaders import WebBaseLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain.embeddings import OpenAIEmbeddings
from langchain.vectorstores import FAISS
from langchain.chains import RetrievalQA
from langchain.chat_models import ChatOpenAI
from langchain.schema import Document
from dotenv import load_dotenv
import os
import fitz  # PyMuPDF
import docx
import io

# Carrega variáveis do .env
load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
use_proxy = os.getenv("USE_PROXY", "false").lower() == "true"

# Define proxy da TOTVS se ativado
if use_proxy:
    os.environ["OPENAI_API_BASE"] = "https://proxy.dta.totvs.ai/v1"
else:
    os.environ.pop("OPENAI_API_BASE", None)

# Criação do chatbot com RAG
def criar_chatbot(fontes: list[str], textos_arquivos: list[str]):
    docs = []

    if fontes:
        loader = WebBaseLoader(fontes)
        docs += loader.load()

    for texto in textos_arquivos:
        docs.append(Document(page_content=texto))

    if not docs:
        raise ValueError("Nenhuma fonte válida fornecida para o chatbot.")

    # Dividir texto em partes
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
    chunks = splitter.split_documents(docs)

    # Embeddings e vetor
    embeddings = OpenAIEmbeddings(openai_api_key=api_key)
    vectorstore = FAISS.from_documents(chunks, embeddings)
    retriever = vectorstore.as_retriever(search_kwargs={"k": 4})

    # Modelo de linguagem
    llm = ChatOpenAI(
        temperature=0.2,
        model="gpt-4",
        openai_api_key=api_key,
    )

    qa_chain = RetrievalQA.from_chain_type(
        llm=llm,
        retriever=retriever,
        return_source_documents=False
    )

    return qa_chain

# Extração de arquivos
def extrair_texto_arquivo(arquivo):
    tipo = arquivo.type
    nome = arquivo.name.lower()

    if tipo == "application/pdf" or nome.endswith(".pdf"):
        return extrair_pdf(arquivo)
    elif tipo == "text/plain" or nome.endswith(".txt"):
        return extrair_txt(arquivo)
    elif tipo == "application/vnd.openxmlformats-officedocument.wordprocessingml.document" or nome.endswith(".docx"):
        return extrair_docx(arquivo)
    else:
        raise ValueError(f"Tipo de arquivo não suportado: {tipo}")

def extrair_pdf(arquivo):
    texto = ""
    with fitz.open(stream=arquivo.read(), filetype="pdf") as doc:
        for pagina in doc:
            texto += pagina.get_text()
    return texto

def extrair_txt(arquivo):
    conteudo = arquivo.read()
    try:
        return conteudo.decode("utf-8")
    except UnicodeDecodeError:
        return conteudo.decode("latin-1")

def extrair_docx(arquivo):
    texto = ""
    doc = docx.Document(io.BytesIO(arquivo.read()))
    for paragrafo in doc.paragraphs:
        texto += paragrafo.text + "\n"
    return texto

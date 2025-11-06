import io
import docx
import fitz
from langchain_community.document_loaders import WebBaseLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain.embeddings import OpenAIEmbeddings
from langchain.vectorstores import FAISS
from langchain.chains import RetrievalQA
from langchain.chat_models import ChatOpenAI
from langchain.schema import Document
from langchain.prompts import PromptTemplate
import os
from dotenv import load_dotenv

# Carrega variáveis do .env
load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
use_proxy = os.getenv("USE_PROXY", "false").lower() == "true"

# Define proxy TOTVS se necessário
if use_proxy:
    os.environ["OPENAI_API_BASE"] = "https://proxy.dta.totvs.ai/v1"
else:
    os.environ.pop("OPENAI_API_BASE", None)


def criar_chatbot(fontes: list[str], textos_arquivos: list[str]):
    """
    Cria um chatbot RAG configurado para responder estritamente com base nas fontes fornecidas.
    Ideal para análise de documentos de privacidade e LGPD.
    """

    docs = []

    # Carregar fontes web, se houver
    if fontes:
        loader = WebBaseLoader(fontes)
        docs += loader.load()

    # Adicionar textos extraídos de arquivos
    for texto in textos_arquivos:
        docs.append(Document(page_content=texto))

    if not docs:
        raise ValueError("Nenhuma fonte válida fornecida para o chatbot.")

    # === Divisão dos textos ===
    splitter = RecursiveCharacterTextSplitter(chunk_size=900, chunk_overlap=200)
    chunks = splitter.split_documents(docs)

    # === Embeddings otimizados para português ===
    embeddings = OpenAIEmbeddings(
        model="text-embedding-3-large",
        openai_api_key=api_key
    )

    vectorstore = FAISS.from_documents(chunks, embeddings)
    retriever = vectorstore.as_retriever(search_kwargs={"k": 6})

    # === Prompt customizado e seguro ===
    prompt_template = """
Você é um assistente especializado em privacidade e proteção de dados (LGPD e GDPR).
Sua tarefa é responder com base **exclusivamente** nas informações do contexto abaixo.

⚠️ Instruções obrigatórias:
- Se a informação solicitada não estiver presente no contexto, diga exatamente:
  "Não encontrei essa informação no documento fornecido."
- Não invente nomes, dados ou políticas que não aparecem nas fontes.
- Sempre responda em português claro e formal.

Contexto (trechos recuperados):
{context}

Pergunta:
{question}

Resposta:
"""

    prompt = PromptTemplate(
        template=prompt_template,
        input_variables=["context", "question"]
    )

    # === Modelo de linguagem ===
    llm = ChatOpenAI(
        temperature=0.0,  # Factual, sem criatividade
        model="gemini-2.5-flash",
        openai_api_key=api_key,
    )

    # === Criação do chain com controle total ===
    qa_chain = RetrievalQA.from_chain_type(
        llm=llm,
        retriever=retriever,
        chain_type="stuff",
        chain_type_kwargs={"prompt": prompt},
        return_source_documents=True  # Mantém as fontes para auditoria
    )

    return qa_chain

def responder_qa_chain(qa_chain, pergunta: str):
    """
    Executa o chain RAG de forma segura, retornando resposta e fontes.
    Usa .invoke() para evitar erro de múltiplos outputs.
    Retorna um dicionário com 'resposta' e 'fontes'.
    """
    resultado = qa_chain.invoke({"query": pergunta})
    resposta = resultado.get("result")
    fontes = resultado.get("source_documents", [])
    return {"resposta": resposta, "fontes": fontes}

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
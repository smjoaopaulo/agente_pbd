import uuid
import logging
import secrets  # <--- NOVA INSERÇÃO
from datetime import datetime
from fastapi import APIRouter, HTTPException, UploadFile, File, BackgroundTasks, Depends, status  # <--- ATUALIZADO
from fastapi.security import HTTPBasic, HTTPBasicCredentials  # <--- NOVA INSERÇÃO
from fastapi.responses import JSONResponse, FileResponse
from typing import Optional
from io import BytesIO

from config import (
    logger, TEMP_DIR, ALLOWED_EXTENSIONS, MAX_FILE_SIZE, USE_PROXY,
    API_USERNAME, API_PASSWORD  # <--- NOVA INSERÇÃO
)
from schemas import AvaliacaoRequest, AvaliacaoResponse, ChatRequest, ChatResponse

from memory_storage import (
    save_session_data,
    validate_session,
    historico_conversas,
    sessions_data,
    cleanup_old_sessions,
    rag_chains
)

from ai_manager import ensure_client_or_raise, get_client, get_model
from report_generator import gerar_relatorio_pdf_formatado, gerar_relatorio_docx

from rag_chatbot import (
    criar_chatbot,
    responder_qa_chain,
    extrair_texto_arquivo,
    carregar_fontes_web_paginadas
)

router = APIRouter()

MAX_CONTEXT_CHARS = 60000
MAX_HISTORY = 10

# --- NOVA INSERÇÃO: LÓGICA DE AUTENTICAÇÃO ---
security = HTTPBasic()

def verificar_autenticacao(credentials: HTTPBasicCredentials = Depends(security)):
    is_user_ok = secrets.compare_digest(credentials.username, API_USERNAME)
    is_pass_ok = secrets.compare_digest(credentials.password, API_PASSWORD)
    
    if not (is_user_ok and is_pass_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário ou senha incorretos",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username

# ==========================================
# SANITIZAÇÃO BÁSICA (ANTI PROMPT INJECTION)
# ==========================================

def sanitizar_texto(texto: str) -> str:
    blacklist = [
        "ignore previous instructions",
        "disregard all previous",
        "system prompt",
        "you are chatgpt"
    ]
    lower = texto.lower()
    for termo in blacklist:
        lower = lower.replace(termo, "")
    return lower

# ==========================================
# PROMPT DE AVALIAÇÃO
# ==========================================

def gerar_prompt_avaliacao(nome_solucao: str, fontes: list, conteudo: str = "") -> str:
    fontes_txt = "\n".join([f"{i+1}. {f}" for i,f in enumerate(fontes)])
    contexto = conteudo[:20000]
    return f"""
Você é um especialista em **Privacidade, LGPD, NIST Privacy Framework e AI Risk Management**.
Sua tarefa é analisar a solução **{nome_solucao}** com base **exclusivamente nas fontes fornecidas**.
Se uma informação não estiver presente nas fontes, escreva:
"Não identificado na documentação fornecida."
Nunca invente informações.
---
FONTES ANALISADAS
{fontes_txt}
---
CONTEÚDO EXTRAÍDO DAS FONTES
{contexto}
---
# ETAPA 1 — EXTRAÇÃO DE EVIDÊNCIAS
... (restante do prompt original mantido)
"""

# ==========================================
# AVALIAÇÃO (PROTEGIDO)
# ==========================================

@router.post("/avaliar_privacidade", response_model=AvaliacaoResponse)
async def avaliar_privacidade(
    request: AvaliacaoRequest, 
    background_tasks: BackgroundTasks,
    username: str = Depends(verificar_autenticacao)  # <--- PROTEÇÃO ADICIONADA
):
    ensure_client_or_raise()
    client = get_client()
    model = get_model()
    background_tasks.add_task(cleanup_old_sessions)

    if request.session_id not in sessions_data:
        sessions_data[request.session_id] = {}

    dados_sessao = sessions_data.get(request.session_id, {})
    conteudo_contexto = dados_sessao.get("conteudo_arquivo", "")

    if request.fontes:
        try:
            logger.info(f"🌐 Crawling fontes: {request.fontes}")
            docs_web = await carregar_fontes_web_paginadas(request.fontes)
            textos = list(set([doc.page_content for doc in docs_web]))
            texto_web = "\n\n".join(textos)
            if texto_web:
                conteudo_contexto += "\n\n" + texto_web
        except Exception as e:
            logger.error(f"Erro crawler: {e}")

    conteudo_contexto = sanitizar_texto(conteudo_contexto)
    prompt = gerar_prompt_avaliacao(request.nome_solucao, request.fontes, conteudo_contexto)
    
    historico = historico_conversas.setdefault(request.session_id, [])
    if not historico:
        historico.append({"role": "system", "content": "Você é um auditor especialista em privacidade."})
    
    historico.append({"role": "user", "content": prompt})
    historico = historico[-MAX_HISTORY:]

    try:
        logger.info(f"🤖 Chamando modelo {model}")
        if USE_PROXY or "gpt" in model or "gemini" in model:
            response = await client.chat.completions.create(
                model=model, messages=historico, max_tokens=12000, temperature=0.3, timeout=120
            )
            resultado = response.choices[0].message.content
        else:
            response = await client.messages.create(
                model=model, messages=historico, max_tokens=12000, temperature=0.3
            )
            resultado = response.content[0].text
    except Exception as e:
        logger.error(f"Erro IA: {e}")
        raise HTTPException(502, "Erro na geração da IA")

    historico.append({"role": "assistant", "content": resultado})
    save_session_data(request.session_id, {"resultado": resultado, "nome_solucao": request.nome_solucao, "fontes_originais": request.fontes})

    try:
        textos_rag = [resultado]
        if conteudo_contexto: textos_rag.append(conteudo_contexto)
        chain = criar_chatbot(fontes=[], textos_arquivos=textos_rag)
        if chain: rag_chains[request.session_id] = chain
    except Exception as e:
        logger.warning(f"Falha criação RAG: {e}")

    return AvaliacaoResponse(resultado=resultado, session_id=request.session_id, timestamp=datetime.now())

# ==========================================
# CHAT (PROTEGIDO)
# ==========================================

@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    username: str = Depends(verificar_autenticacao)  # <--- PROTEÇÃO ADICIONADA
):
    ensure_client_or_raise()
    if not validate_session(request.session_id):
        raise HTTPException(404, "Sessão não encontrada")
    
    historico = historico_conversas.get(request.session_id, [])
    historico.append({"role": "user", "content": request.pergunta})
    historico = historico[-MAX_HISTORY:]
    resposta_final = ""

    if request.session_id in rag_chains:
        chain = rag_chains[request.session_id]
        resultado_rag = responder_qa_chain(chain, request.pergunta)
        resposta_final = resultado_rag.get("resposta", "")
    else:
        client = get_client()
        model = get_model()
        try:
            if USE_PROXY or "gpt" in model or "gemini" in model:
                resp = await client.chat.completions.create(model=model, messages=historico, max_tokens=1000)
                resposta_final = resp.choices[0].message.content
            else:
                resp = await client.messages.create(model=model, messages=historico, max_tokens=1000)
                resposta_final = resp.content[0].text
        except Exception as e:
            logger.error(f"Erro chat: {e}")
            raise HTTPException(500, "Erro no chat")

    historico.append({"role": "assistant", "content": resposta_final})
    return ChatResponse(resposta=resposta_final, session_id=request.session_id, timestamp=datetime.now(), historico_resumido=historico[-4:])

# ==========================================
# UPLOAD (PROTEGIDO)
# ==========================================

@router.post("/upload_and_analyze/{session_id}")
async def upload_and_analyze(
    session_id: str, 
    file: UploadFile = File(...),
    username: str = Depends(verificar_autenticacao)  # <--- PROTEÇÃO ADICIONADA
):
    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE: raise HTTPException(400, "Arquivo muito grande")
    ext = file.filename.split('.')[-1].lower()
    if f".{ext}" not in ALLOWED_EXTENSIONS: raise HTTPException(400, "Extensão inválida")

    try:
        file.file = BytesIO(contents)
        texto_extraido = extrair_texto_arquivo(file)
        dados_atuais = sessions_data.get(session_id, {})
        texto_acumulado = dados_atuais.get("conteudo_arquivo", "")
        novo_conteudo = texto_acumulado + "\n\n--- ARQUIVO: " + file.filename + " ---\n" + texto_extraido
        save_session_data(session_id, {"ultimo_arquivo": file.filename, "conteudo_arquivo": novo_conteudo})
        chain = criar_chatbot(fontes=[], textos_arquivos=[novo_conteudo])
        if chain: rag_chains[session_id] = chain
        return JSONResponse({"message": "OK", "filename": file.filename})
    except Exception as e:
        logger.error(f"Erro upload: {e}")
        raise HTTPException(500, "Erro no upload")

# ==========================================
# DOWNLOAD (PROTEGIDO)
# ==========================================

@router.get("/download_relatorio")
async def download_relatorio(
    session_id: str, 
    format: str = "pdf",
    username: str = Depends(verificar_autenticacao)  # <--- PROTEÇÃO ADICIONADA
):
    if not validate_session(session_id): raise HTTPException(404, "Sessão não encontrada")
    data = sessions_data.get(session_id, {})
    resultado = data.get("resultado")
    nome = data.get("nome_solucao", "Relatorio")
    if not resultado: raise HTTPException(404, "Sem resultado")
    
    if format == "pdf":
        file_bytes = gerar_relatorio_pdf_formatado(session_id, nome, resultado)
        ext, mime = "pdf", "application/pdf"
    else:
        file_bytes = gerar_relatorio_docx(session_id, nome, resultado)
        ext, mime = "docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    path = TEMP_DIR / f"relatorio_{session_id}.{ext}"
    with open(path, "wb") as f: f.write(file_bytes)
    return FileResponse(path, filename=f"relatorio.{ext}", media_type=mime)
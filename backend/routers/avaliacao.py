import uuid
import logging
from datetime import datetime
from fastapi import APIRouter, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from typing import Optional
from io import BytesIO

from config import logger, TEMP_DIR, ALLOWED_EXTENSIONS, MAX_FILE_SIZE, USE_PROXY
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

def gerar_prompt_avaliacao(nome_solucao: str, fontes: list, conteudo_arquivo: str = "") -> str:

    fontes_txt = "\n".join([f"{i+1}. {fonte}" for i, fonte in enumerate(fontes)])

    contexto_arquivo = ""

    if conteudo_arquivo:
        contexto_arquivo = f"""

### CONTEXTO EXTRAÍDO DE DOCUMENTOS E LINKS
Use este conteúdo como base da análise.

{conteudo_arquivo[:60000]}
"""

    return f"""
Você é um **Especialista Sênior em Privacidade, Segurança da Informação e Compliance (DPO / CISO)**.

Sua missão é realizar uma **avaliação técnica e regulatória completa** da solução:

SOLUÇÃO: **{nome_solucao}**

Baseie sua análise **exclusivamente nas fontes fornecidas**.

Se alguma informação não estiver presente nas fontes, escreva explicitamente:

"Não identificado na documentação fornecida."

Nunca invente informações.

---

# FONTES UTILIZADAS

{fontes_txt}

{contexto_arquivo}

---

# INSTRUÇÕES IMPORTANTES

1. Analise todas as fontes disponíveis.
2. Identifique dados pessoais tratados.
3. Avalie aderência à LGPD.
4. Avalie riscos conforme NIST Privacy Framework.
5. Avalie riscos relacionados a IA conforme NIST AI RMF.
6. Gere um relatório técnico estruturado.

Se o relatório for muito longo, **continue escrevendo até completar todas as seções**.

---

# RELATÓRIO DE AVALIAÇÃO DE PRIVACIDADE E IA

## 1. PERFIL DA SOLUÇÃO

### 1.1 Identificação
- Nome da Solução: {nome_solucao}
- Fornecedor:
- Categoria da solução:
- Tipo de tecnologia (IA, SaaS, API, etc):

### 1.2 Tratamento de Dados
- Finalidade do processamento de dados:
- Dados pessoais coletados:
- Dados sensíveis tratados:
- Volumetria estimada:

### 1.3 Infraestrutura
- Localização de processamento:
- Armazenamento de dados:
- Subprocessadores conhecidos:

| Nome | Função | Localização |
|-----|------|------|
| | | |

---

## 2. SCORE PRIVACY BY DESIGN (LGPD)

Avalie cada princípio.

| Princípio | Avaliação | Justificativa Técnica |
|-----------|-----------|----------------------|
| Minimização de dados | ⚫ / 🟡 / 🔴 | |
| Finalidade | ⚫ / 🟡 / 🔴 | |
| Retenção e descarte | ⚫ / 🟡 / 🔴 | |
| Segurança e criptografia | ⚫ / 🟡 / 🔴 | |
| Transparência | ⚫ / 🟡 / 🔴 | |
| Controle do titular | ⚫ / 🟡 / 🔴 | |

Legenda:

⚫ Adequado  
🟡 Parcial  
🔴 Crítico

---

## 3. NIST PRIVACY FRAMEWORK

| Função | Status | Justificativa |
|------|------|------|
| IDENTIFY | | |
| GOVERN | | |
| CONTROL | | |
| PROTECT | | |

---

## 4. NIST AI RISK MANAGEMENT FRAMEWORK

Avalie riscos relacionados ao uso de IA.

- Risco de viés algorítmico:
- Transparência e explicabilidade:
- Segurança adversarial:
- Governança do modelo:

---

## 5. MATRIZ DE RISCOS

| Risco Identificado | Severidade | Recomendação |
|------|------|------|
| | Alto / Médio / Baixo | |

---

## 6. CONCLUSÃO EXECUTIVA

STATUS FINAL:

Aprovada  
Aprovada com Ressalvas  
Reprovada

Justificativa da decisão:

Plano de ação recomendado:

1.
2.
3.
"""

# ==========================================
# AVALIAÇÃO
# ==========================================

@router.post("/avaliar_privacidade", response_model=AvaliacaoResponse)
async def avaliar_privacidade(request: AvaliacaoRequest, background_tasks: BackgroundTasks):

    ensure_client_or_raise()

    client = get_client()
    model = get_model()

    background_tasks.add_task(cleanup_old_sessions)

    if request.session_id not in sessions_data:
        sessions_data[request.session_id] = {}

    dados_sessao = sessions_data.get(request.session_id, {})

    conteudo_contexto = dados_sessao.get("conteudo_arquivo", "")

    docs_web = []

    if request.fontes:

        try:

            logger.info(f"🌐 Crawling fontes: {request.fontes}")

            docs_web = await carregar_fontes_web_paginadas(
                request.fontes,
                max_paginas=8
            )

            textos = list(set([doc.page_content for doc in docs_web]))

            texto_web = "\n\n".join(textos)

            if texto_web:
                conteudo_contexto += "\n\n" + texto_web

        except Exception as e:

            logger.error(f"Erro crawler: {e}")

    conteudo_contexto = sanitizar_texto(conteudo_contexto)

    prompt = gerar_prompt_avaliacao(
        request.nome_solucao,
        request.fontes,
        conteudo_contexto
    )

    historico = historico_conversas.setdefault(request.session_id, [])

    if not historico:

        historico.append({
            "role": "system",
            "content": "Você é um auditor especialista em privacidade."
        })

    historico.append({
        "role": "user",
        "content": prompt
    })

    historico = historico[-MAX_HISTORY:]

    try:

        logger.info(f"🤖 Chamando modelo {model}")

        if USE_PROXY or "gpt" in model or "gemini" in model:

            response = await client.chat.completions.create(
                model=model,
                messages=historico,
                max_tokens=12000,
                temperature=0.3
            )

            resultado = response.choices[0].message.content

        else:

            response = await client.messages.create(
                model=model,
                messages=historico,
                max_tokens=12000,
                temperature=0.3
            )

            resultado = response.content[0].text

    except Exception as e:

        logger.error(f"Erro IA: {e}")

        raise HTTPException(502, "Erro na geração da IA")

    historico.append({
        "role": "assistant",
        "content": resultado
    })

    save_session_data(
        request.session_id,
        {
            "resultado": resultado,
            "nome_solucao": request.nome_solucao,
            "fontes_originais": request.fontes
        }
    )

    # =========================
    # CRIAÇÃO DO RAG
    # =========================

    try:

        textos_rag = [resultado]

        if conteudo_contexto:
            textos_rag.append(conteudo_contexto)

        chain = criar_chatbot(
            fontes=[],
            textos_arquivos=textos_rag
        )

        if chain:
            rag_chains[request.session_id] = chain

    except Exception as e:

        logger.warning(f"Falha criação RAG: {e}")

    return AvaliacaoResponse(
        resultado=resultado,
        session_id=request.session_id,
        timestamp=datetime.now()
    )


# ==========================================
# CHAT
# ==========================================

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):

    ensure_client_or_raise()

    if not validate_session(request.session_id):

        raise HTTPException(404, "Sessão não encontrada")

    historico = historico_conversas.get(request.session_id, [])

    historico.append({
        "role": "user",
        "content": request.pergunta
    })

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

                resp = await client.chat.completions.create(
                    model=model,
                    messages=historico,
                    max_tokens=1000
                )

                resposta_final = resp.choices[0].message.content

            else:

                resp = await client.messages.create(
                    model=model,
                    messages=historico,
                    max_tokens=1000
                )

                resposta_final = resp.content[0].text

        except Exception as e:

            logger.error(f"Erro chat: {e}")

            raise HTTPException(500, "Erro no chat")

    historico.append({
        "role": "assistant",
        "content": resposta_final
    })

    return ChatResponse(
        resposta=resposta_final,
        session_id=request.session_id,
        timestamp=datetime.now(),
        historico_resumido=historico[-4:]
    )


# ==========================================
# UPLOAD
# ==========================================

@router.post("/upload_and_analyze/{session_id}")
async def upload_and_analyze(session_id: str, file: UploadFile = File(...)):

    contents = await file.read()

    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(400, "Arquivo muito grande")

    ext = file.filename.split('.')[-1].lower()

    if f".{ext}" not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, "Extensão inválida")

    try:

        file.file = BytesIO(contents)

        texto_extraido = extrair_texto_arquivo(file)

        dados_atuais = sessions_data.get(session_id, {})

        texto_acumulado = dados_atuais.get("conteudo_arquivo", "")

        novo_conteudo = (
            texto_acumulado
            + "\n\n--- ARQUIVO: "
            + file.filename
            + " ---\n"
            + texto_extraido
        )

        save_session_data(
            session_id,
            {
                "ultimo_arquivo": file.filename,
                "conteudo_arquivo": novo_conteudo
            }
        )

        chain = criar_chatbot(
            fontes=[],
            textos_arquivos=[novo_conteudo]
        )

        if chain:
            rag_chains[session_id] = chain

        return JSONResponse({
            "message": "OK",
            "filename": file.filename
        })

    except Exception as e:

        logger.error(f"Erro upload: {e}")

        raise HTTPException(500, "Erro no upload")


# ==========================================
# DOWNLOAD
# ==========================================

@router.get("/download_relatorio")
async def download_relatorio(session_id: str, format: str = "pdf"):

    if not validate_session(session_id):
        raise HTTPException(404, "Sessão não encontrada")

    data = sessions_data.get(session_id, {})

    resultado = data.get("resultado")

    nome = data.get("nome_solucao", "Relatorio")

    if not resultado:
        raise HTTPException(404, "Sem resultado")

    if format == "pdf":

        file_bytes = gerar_relatorio_pdf_formatado(
            session_id,
            nome,
            resultado
        )

        ext = "pdf"
        mime = "application/pdf"

    else:

        file_bytes = gerar_relatorio_docx(
            session_id,
            nome,
            resultado
        )

        ext = "docx"
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    path = TEMP_DIR / f"relatorio_{session_id}.{ext}"

    with open(path, "wb") as f:
        f.write(file_bytes)

    return FileResponse(
        path,
        filename=f"relatorio.{ext}",
        media_type=mime
    )
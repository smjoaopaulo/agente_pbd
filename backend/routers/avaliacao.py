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
from urllib.parse import urljoin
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
# DESCOBERTA DE PÁGINAS RELEVANTES
# ==========================================

def descobrir_paginas_relevantes(fontes: list) -> list:

    caminhos_importantes = [
        "/privacy",
        "/privacy-policy",
        "/politica-de-privacidade",
        "/privacy_notice",
        "/terms",
        "/terms-of-service",
        "/legal",
        "/security",
        "/gdpr",
        "/data-processing",
        "/dpa"
    ]

    urls_descobertas = []

    if not fontes:
        return []

    for base in fontes:

        if not base:
            continue

        base = base.rstrip("/")

        urls_descobertas.append(base)

        for caminho in caminhos_importantes:

            try:
                urls_descobertas.append(urljoin(base, caminho))
            except Exception:
                continue

    urls_descobertas = list(set(urls_descobertas))

    return urls_descobertas[:10]

# ==========================================
# SANITIZAÇÃO BÁSICA (ANTI PROMPT INJECTION)
# ==========================================

def sanitizar_texto(texto: str) -> str:

    blacklist = [
        "ignore previous instructions",
        "disregard all previous",
        "system prompt",
        "you are chatgpt",
        "act as",
        "developer mode",
        "jailbreak"
    ]

    texto_limpo = texto.lower()

    for termo in blacklist:
        texto_limpo = texto_limpo.replace(termo, "")

    return texto_limpo

# ==========================================
# CONTEXTO PARA RELATÓRIO (RAG)
# ==========================================

def gerar_contexto_para_relatorio(chain):

    try:

        resposta = responder_qa_chain(
            chain,
            "Liste todas as informações relevantes sobre privacidade, dados pessoais, segurança, infraestrutura, IA e subprocessadores."
        )

        return resposta.get("resposta", "")

    except Exception as e:

        logger.warning(f"Erro gerar contexto RAG: {e}")

        return ""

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

Antes de gerar o relatório, identifique nas fontes as seguintes informações.

Responda apenas com o que estiver presente nas fontes.

Fornecedor:
Categoria da solução:
Tipo de tecnologia (SaaS, IA, API, etc):
Localização da infraestrutura:
Subprocessadores:
Dados pessoais coletados:
Finalidade do tratamento:
Dados sensíveis:
Uso de IA:
Medidas de segurança:
Transferência internacional de dados:

---

# ETAPA 2 — RELATÓRIO DE AVALIAÇÃO

Agora gere o relatório usando **apenas as evidências identificadas acima**.

## 1. PERFIL DA SOLUÇÃO

### Identificação
Nome da solução: {nome_solucao}
Fornecedor:
Categoria:
Tecnologia:

### Tratamento de dados
Finalidade:
Dados pessoais coletados:
Dados sensíveis:
Volumetria:

### Infraestrutura
Localização:
Armazenamento:
Subprocessadores:

---

## 2. SCORE LGPD

| Princípio | Avaliação | Justificativa |
|---|---|---|
| Minimização | | |
| Finalidade | | |
| Retenção | | |
| Segurança | | |
| Transparência | | |
| Direitos do titular | | |

---

## 3. NIST PRIVACY FRAMEWORK

| Função | Status | Justificativa |
|---|---|---|
| IDENTIFY | | |
| GOVERN | | |
| CONTROL | | |
| PROTECT | | |

---

## 4. NIST AI RISK MANAGEMENT

- Viés algorítmico:
- Explicabilidade:
- Segurança adversarial:
- Governança do modelo:

---

## 5. MATRIZ DE RISCO

| Risco | Severidade | Recomendação |
|---|---|---|

---

## 6. CONCLUSÃO

Status final:
Aprovada / Aprovada com ressalvas / Reprovada

Justificativa técnica:

Plano de ação:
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

    dados_sessao = sessions_data.get(request.session_id, {})

    conteudo_contexto = dados_sessao.get("conteudo_arquivo", "")

    docs_web = []

    # ====================================
    # DESCOBERTA INTELIGENTE DE PÁGINAS
    # ====================================

    urls_para_crawler = []

    if request.fontes:
        urls_para_crawler = [
            u for u in descobrir_paginas_relevantes(request.fontes)
            if u.startswith("http")
        ]

    logger.info(f"🔎 URLs descobertas: {urls_para_crawler}")

    docs_web = []

    if urls_para_crawler:

        try:

            docs_web = await carregar_fontes_web_paginadas(
                urls_para_crawler,
                max_paginas=min(5, len(urls_para_crawler))
            )

        except Exception as e:

            logger.error(f"Erro crawler web: {e}")

    # ====================================
    # TEXTO WEB PARA RAG
    # ====================================

    textos_rag = []

    if docs_web:

        textos_web = [doc.page_content[:4000] for doc in docs_web]

        textos_rag.extend(textos_web)

    if conteudo_contexto:

        textos_rag.append(conteudo_contexto)

    # ====================================
    # CRIAÇÃO DO RAG
    # ====================================

    chain = None

    try:

        chain = criar_chatbot(
            fontes=[],
            textos_arquivos=textos_rag
        )

        if chain:

            rag_chains[request.session_id] = chain

            logger.info("RAG criado com sucesso")

    except Exception as e:

        logger.warning(f"Erro criação RAG: {e}")

    # ====================================
    # GERAÇÃO DE CONTEXTO INTELIGENTE
    # ====================================

    contexto_final = ""

    if chain:

        try:

            contexto_final = gerar_contexto_para_relatorio(chain)

        except Exception as e:

            logger.warning(f"Erro gerar contexto RAG: {e}")

    # fallback caso RAG falhe
    if not contexto_final:

        textos_fallback = []

        if textos_rag:

            textos_fallback = textos_rag

        contexto_final = "\n\n".join(t for t in textos_fallback if t and isinstance(t, str))[:12000]

    # ====================================
    # PROMPT
    # ====================================

    prompt = gerar_prompt_avaliacao(
    request.nome_solucao,
    request.fontes or [],
    contexto_final
    )

    prompt = sanitizar_texto(prompt)

    historico = historico_conversas.setdefault(request.session_id, [])

    if not historico:
        historico.append({
            "role": "system",
            "content": "Você é um auditor sênior de privacidade."
        })

    historico.append({
        "role": "user",
        "content": prompt
    })

    # ====================================
    # CHAMADA AO LLM
    # ====================================

    try:

        logger.info(f"🤖 Enviando para modelo {model}")

        response = await client.chat.completions.create(
            model=model,
            messages=historico,
            max_tokens=8000,
            temperature=0.3
        )

        resultado = response.choices[0].message.content

    except Exception as e:

        logger.error(f"Erro IA: {e}")

        raise HTTPException(
            status_code=502,
            detail="Erro na geração da IA"
        )

    historico.append({
        "role": "assistant",
        "content": resultado
    })

    historico_conversas[request.session_id] = historico[-MAX_HISTORY:]

    # ====================================
    # SALVA SESSÃO
    # ====================================

    save_session_data(
        request.session_id,
        {
            "resultado": resultado,
            "nome_solucao": request.nome_solucao,
            "fontes_originais": request.fontes
        }
    )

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

    historico_conversas[request.session_id] = historico[-MAX_HISTORY:]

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

    ext = file.filename.rsplit('.', 1)[-1].lower()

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
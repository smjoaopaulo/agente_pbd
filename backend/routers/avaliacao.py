import uuid
import logging
from datetime import datetime
from fastapi import APIRouter, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from typing import Optional
from io import BytesIO
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup  # type: ignore[import-not-found]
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
    """Retorna lista de URLs a partir de bases, adicionando caminhos comuns (privacy, terms, etc)."""
    caminhos = [
        "/privacy", "/privacy-policy", "/privacy_policy", "/privacy-notice",
        "/politica-de-privacidade", "/privacy_notice", "/terms", "/terms-of-service",
        "/legal", "/security", "/trust", "/gdpr", "/compliance",
        "/data-processing", "/data-processing-addendum", "/dpa"
    ]
    urls = []
    if not fontes:
        return []
    for base in fontes:
        if not base:
            continue
        base = base.rstrip("/")
        urls.append(base)
        for caminho in caminhos:
            try:
                urls.append(urljoin(base, caminho))
            except Exception:
                pass
    return list(set(urls))[:12]


def descobrir_links_relevantes(base_url):

    palavras = [
        "privacy",
        "privacidade",
        "terms",
        "legal",
        "security",
        "trust",
        "gdpr",
        "compliance",
        "data"
    ]

    links_encontrados = []

    try:

        r = requests.get(base_url, timeout=10)

        soup = BeautifulSoup(r.text, "html.parser")

        for a in soup.find_all("a", href=True):

            href = a["href"]

            if any(p in href.lower() for p in palavras):

                link = urljoin(base_url, href)

                links_encontrados.append(link)

    except Exception as e:

        logger.warning(f"Erro descobrir links: {e}")

    return list(set(links_encontrados))

# ==========================================

# SANITIZAÇÃO

# ==========================================

def sanitizar_texto(texto: str) -> str:

    blacklist = [
        "ignore previous instructions",
        "system prompt",
        "developer mode",
        "jailbreak",
        "act as"
    ]

    texto_limpo = texto.lower()

    for termo in blacklist:
        texto_limpo = texto_limpo.replace(termo, "")

    return texto_limpo

# ==========================================

# EXTRAÇÃO RAG

# ==========================================

def gerar_contexto_para_relatorio(chain):

    perguntas = [
        "Quem é o fornecedor da solução?",
        "Quais dados pessoais são coletados?",
        "Qual a finalidade do tratamento de dados?",
        "Existe política de privacidade?",
        "Onde a infraestrutura está localizada?",
        "Quais medidas de segurança são descritas?",
        "A solução utiliza inteligência artificial?",
        "Há transferência internacional de dados?",
        "Existem subprocessadores ou parceiros?"
    ]

    respostas = []

    for pergunta in perguntas:
        try:
            r = responder_qa_chain(chain, pergunta)
            texto = r.get("resposta", "")

            if texto and len(texto) > 20:
                respostas.append(texto)

        except Exception as e:
            logger.warning(f"Erro RAG pergunta {pergunta}: {e}")

    return "\n\n".join(respostas)

# ==========================================

# PROMPT

# ==========================================

def gerar_prompt_avaliacao(nome_solucao: str, fontes: list, contexto: str):

    fontes_txt = "\n".join([f"{i+1}. {f}" for i,f in enumerate(fontes)])

    return f"""
Você é um **auditor sênior de privacidade, LGPD e AI Governance**.

Sua tarefa é avaliar a solução **{nome_solucao}** usando **exclusivamente as evidências fornecidas abaixo**.

Nunca invente informações.

Se algo não estiver presente nas evidências, escreva:

"Não identificado na documentação analisada."

---

# FONTES ANALISADAS

{fontes_txt}

---

# EVIDÊNCIAS EXTRAÍDAS DAS FONTES

{contexto}

---

# ETAPA 1 — EXTRAÇÃO DE EVIDÊNCIAS

Analise as evidências e identifique as seguintes informações.

Fornecedor:
Categoria da solução:
Tipo de tecnologia (SaaS, IA, API etc):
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

Utilizando **apenas as evidências identificadas acima**, gere o relatório.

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

# ENDPOINT PRINCIPAL

# ==========================================

@router.post("/avaliar_privacidade", response_model=AvaliacaoResponse)
async def avaliar_privacidade(request: AvaliacaoRequest, background_tasks: BackgroundTasks):

    ensure_client_or_raise()

    client = get_client()
    model = get_model()

    background_tasks.add_task(cleanup_old_sessions)

    dados_sessao = sessions_data.get(request.session_id, {})
    conteudo_contexto = dados_sessao.get("conteudo_arquivo", "")

    urls_para_crawler = []

    if request.fontes:

        # Descoberta padrão de páginas conhecidas
        urls_para_crawler = [
            u for u in descobrir_paginas_relevantes(request.fontes)
            if u.startswith("http")
        ]

        # Descoberta inteligente de links dentro da homepage
        for base in request.fontes:

            try:

                novos_links = descobrir_links_relevantes(base)

                urls_para_crawler.extend(novos_links)

            except Exception as e:

                logger.warning(f"Erro ao descobrir links em {base}: {e}")

    # Remove duplicados
    urls_para_crawler = list(set(urls_para_crawler))

    logger.info(f"URLs descobertas para crawler: {urls_para_crawler}")

    docs_web = []

    if urls_para_crawler:

        try:

            # Carrega mais páginas para evitar perda de evidências importantes em URL.
            docs_web = await carregar_fontes_web_paginadas(
                urls_para_crawler,
                max_paginas=min(12, len(urls_para_crawler))
            )

            logger.info(f"Total de páginas carregadas: {len(docs_web)}")

            for d in docs_web:

                metadata = getattr(d, "metadata", {})

                url = metadata.get("source") or metadata.get("url") or metadata.get("loc")

                logger.info(f"Página indexada: {url}")

        except Exception as e:

            logger.error(f"Erro crawler web: {e}")

    textos_rag = []

    # CHUNKING INTELIGENTE
    for doc in docs_web:
        texto = doc.page_content

        if not texto:
            continue

        chunk = 2200
        partes = [
            texto[i:i+chunk]
            for i in range(0, len(texto), chunk)
        ]
        # Antes limitava a 3 partes e perdia seções de compliance em páginas longas.
        textos_rag.extend(partes[:8])

    if conteudo_contexto:
        textos_rag.append(conteudo_contexto)

    chain = None

    try:
        chain = criar_chatbot(
            fontes=[],
            textos_arquivos=textos_rag
        )
        if chain:
            rag_chains[request.session_id] = chain
    except Exception as e:
        logger.warning(f"Erro criação RAG: {e}")

    contexto_final = ""

    if chain:
        try:
            contexto_final = gerar_contexto_para_relatorio(chain)
        except Exception:
            pass

    if not contexto_final:
        contexto_final = "\n\n".join(t for t in textos_rag if t and isinstance(t, str))[:12000]

    prompt = gerar_prompt_avaliacao(
        request.nome_solucao,
        request.fontes or [],
        contexto_final
    )

    prompt = sanitizar_texto(prompt)

    historico = historico_conversas.setdefault(request.session_id, [])

    historico.append({
        "role": "user",
        "content": prompt
    })

    try:
        response = await client.chat.completions.create(
            model=model,
            messages=historico,
            max_tokens=6000,
            temperature=0.2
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
@router.get("/ajuda", response_class=JSONResponse)
async def obter_ajuda():
    """
    Retorna a documentação e mensagem de boas-vindas do Agente.
    Pode ser consumido por um botão 'Documentação' no frontend.
    """
    return {
        "boas_vindas": "Bem-vindo ao Auditor de Privacidade IA! Sou seu assistente especializado em conformidade e LGPD.",
        "descricao": (
            "Utilizo IA generativa e navegação automatizada para auditar soluções. "
            "Posso ler seus arquivos PDF/Docx e também varrer sites em tempo real."
        ),
        "passos": [
            "1. Inicie uma sessão enviando um nome de solução.",
            "2. (Opcional) Faça upload de documentos para análise contextual.",
            "3. Forneça URLs (ex: política da Salesbud) para extração dinâmica.",
            "4. Receba um relatório estruturado baseado em evidências reais."
        ],
        "frameworks": ["LGPD", "NIST Privacy Framework", "NIST AI RMF"],
        "dica": "Minha limpeza de dados remove ruídos como '' para garantir precisão total."
    }
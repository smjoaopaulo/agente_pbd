from datetime import datetime
from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends, status, UploadFile, File
from fastapi.responses import JSONResponse
from urllib.parse import urljoin
from jose import jwt, JWTError
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from config import JWT_SECRET, ALGORITHM
import requests
from bs4 import BeautifulSoup  # type: ignore[import-not-found]
from config import logger
from schemas import AvaliacaoRequest, AvaliacaoResponse
from memory_storage import (
    save_session_data,
    historico_conversas,
    sessions_data,
    cleanup_old_sessions,
    rag_chains
)

from ai_manager import ensure_client_ready_or_raise, get_client, get_model

from rag_chatbot import (
    criar_chatbot,
    responder_qa_chain,
    carregar_fontes_web_paginadas,
    extrair_texto_arquivo
)

router = APIRouter()

MAX_CONTEXT_CHARS = 60000
MAX_HISTORY = 10

# ==========================================
# SEGURANÇA: VALIDAÇÃO DE TOKEN
# ==========================================

security = HTTPBearer()

def validar_token_jwt(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        # Valida a assinatura do token usando a secret do config.py
        payload = jwt.decode(token, JWT_SECRET, algorithms=[ALGORITHM])
        email: str = payload.get("email")
        
        if email is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token inválido: email não encontrado"
            )
        return email 
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas ou expiradas",
            headers={"WWW-Authenticate": "Bearer"},
        )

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
    palavras = ["privacy", "privacidade", "terms", "legal", "security", "trust", "gdpr", "compliance", "data"]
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
    blacklist = ["ignore previous instructions", "system prompt", "developer mode", "jailbreak", "act as"]
    texto_limpo = texto.lower()
    for termo in blacklist:
        texto_limpo = texto_limpo.replace(termo, "")
    return texto_limpo

# ==========================================
# EXTRAÇÃO RAG
# ==========================================

def gerar_contexto_para_relatorio(chain):
    perguntas = [
        "Quem é o fornecedor e qual o endereço da sede?",
        "A solução é SaaS ou IA?",
        "Quais são os nomes de TODOS os subprocessadores e ferramentas de terceiros citados?",
        "Quais são as medidas de segurança técnicas e organizacionais (criptografia, backup, etc)?",
        "Onde os dados são armazenados e para onde são transferidos internacionalmente?",
        "Qual o prazo de retenção de dados e política de exclusão por inatividade?",
        "Quais dados pessoais e sensíveis são coletados?",
        "Como a IA é governada e quais os direitos de revisão de decisões automatizadas?"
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
Você é um **auditor sênior de privacidade, LGPD e AI Governance**, especialista em análise de evidências documentais e conformidade regulatória.
Sua tarefa é realizar uma auditoria profunda na solução **{nome_solucao}** baseando-se **exclusivamente** no contexto fornecido abaixo.

### DIRETRIZES DE AUDITORIA (Rigor Técnico):
1. **Identificação de Evidências Implícitas**: Seja minucioso. Informações sobre infraestrutura e segurança muitas vezes não estão em seções óbvias, mas aparecem em "Transferência Internacional", "Relação com Terceiros" ou no rodapé/introdução (ex: endereço da sede).
2. **Mapeamento de Subprocessadores**: Identifique todos os parceiros tecnológicos e ferramentas de terceiros mencionados (ex: AWS, Stripe, Google, DigitalOcean, Cloudflare). Se uma ferramenta é citada como prestadora de serviço ou suporte, ela é um Suboperador/Subprocessador.
3. **Localização e Infraestrutura**: Utilize a sede da empresa e os provedores de nuvem citados para determinar a localização da infraestrutura. Se o documento cita sede em NY/EUA e uso de AWS/DigitalOcean, a infraestrutura é internacional nestas jurisdições.
4. **Segurança da Informação**: Procure por listas de medidas técnicas. Não ignore termos como "criptografia", "backup", "controle de acesso", "confidencialidade" ou "recuperação de desastres".
5. **Rigor de Resposta**: Se, após análise exaustiva de todo o contexto, a informação realmente não constar, escreva exatamente: "Não identificado na documentação analisada."

---
# FONTES ANALISADAS
{fontes_txt}

---
# EVIDÊNCIAS EXTRAÍDAS DAS FONTES (CONTEXTO RAG)
{contexto}

---
# ESTRUTURA DO OUTPUT OBRIGATÓRIA

## ETAPA 1 — EXTRAÇÃO DE EVIDÊNCIAS
**Fornecedor:** (Nome completo da empresa e endereço da sede/CNPJ se disponível)
**Categoria da solução:** (Ex: Assistente Virtual de IA, Plataforma SaaS, etc)
**Tipo de tecnologia:** (SaaS, IA, API, etc)
**Localização da infraestrutura:** (Países e Provedores de Hospedagem/Cloud identificados)
**Subprocessadores:** (Liste todos os parceiros e ferramentas de terceiros identificados)
**Dados pessoais coletados:** (Liste as categorias: cadastrais, financeiros, identificadores eletrônicos, etc)
**Finalidade do tratamento:** (Descreva os objetivos principais do uso dos dados)
**Dados sensíveis:** (Identifique se há coleta ou menção a dados sensíveis/biométricos)
**Uso de IA:** (Descreva como a IA é aplicada e se há menção a modelos éticos)
**Medidas de segurança:** (Liste as medidas técnicas e organizacionais encontradas)
**Transferência internacional de dados:** (Identifique países de destino e mecanismos como Cláusulas Padrão/SCCs)

## ETAPA 2 — RELATÓRIO DE AVALIAÇÃO (Markdown)

### 1. PERFIL DA SOLUÇÃO
**Identificação**: Nome, Fornecedor e Sede.
**Tratamento de Dados**: Resumo de dados, finalidade e volumetria (se citada).
**Infraestrutura**: Localização, armazenamento e parceiros críticos.

### 2. SCORE LGPD
| Princípio | Avaliação | Justificativa Técnica |
|---|---|---|
| Minimização | | |
| Finalidade | | |
| Retenção | | |
| Segurança | | |
| Transparência | | |
| Direitos do titular | | |

### 3. NIST PRIVACY FRAMEWORK
| Função | Status | Justificativa |
|---|---|---|
| IDENTIFY | | |
| GOVERN | | |
| CONTROL | | |
| PROTECT | | |

### 4. NIST AI RISK MANAGEMENT
- **Viés algorítmico**:
- **Explicabilidade**:
- **Segurança adversarial**:
- **Governança do modelo**:

### 5. MATRIZ DE RISCO
| Risco Identificado | Severidade | Recomendação de Mitigação |
|---|---|---|

### 6. CONCLUSÃO
**Status Final**: (Aprovada / Aprovada com Ressalvas / Reprovada)
**Justificativa Técnica**: (Resumo do parecer do auditor)
**Plano de Ação**:
1. (Ponto de melhoria 1)
2. (Ponto de melhoria 2)
"""

# ==========================================
# ENDPOINT PRINCIPAL
# ==========================================

@router.post("/avaliar_privacidade", response_model=AvaliacaoResponse)
async def avaliar_privacidade(
    request: AvaliacaoRequest, 
    background_tasks: BackgroundTasks, 
    user_email: str = Depends(validar_token_jwt)
):
    await ensure_client_ready_or_raise()
    client = get_client()
    model = get_model()
    background_tasks.add_task(cleanup_old_sessions)

    # Recupera textos de arquivos da sessão
    dados_sessao = sessions_data.get(request.session_id, {})
    conteudo_contexto = dados_sessao.get("conteudo_arquivo", "")

    urls_para_crawler = []
    if request.fontes:
        urls_para_crawler = [u for u in descobrir_paginas_relevantes(request.fontes) if u.startswith("http")]
        for base in request.fontes:
            try:
                novos_links = descobrir_links_relevantes(base)
                urls_para_crawler.extend(novos_links)
            except Exception as e:
                logger.warning(f"Erro ao descobrir links em {base}: {e}")

    urls_para_crawler = list(set(urls_para_crawler))
    docs_web = []

    if urls_para_crawler:
        try:
            docs_web = await carregar_fontes_web_paginadas(urls_para_crawler, max_paginas=min(12, len(urls_para_crawler)))
        except Exception as e:
            logger.error(f"Erro crawler web: {e}")

    textos_rag = []
    for doc in docs_web:
        texto = doc.page_content
        if not texto: continue
        chunk = 2200
        partes = [texto[i:i+chunk] for i in range(0, len(texto), chunk)]
        textos_rag.extend(partes[:8])

    if conteudo_contexto:
        textos_rag.append(conteudo_contexto)

    chain = None
    try:
        chain = criar_chatbot(fontes=[], textos_arquivos=textos_rag)
        if chain:
            rag_chains[request.session_id] = chain
    except Exception as e:
        logger.warning(f"Erro criação RAG: {e}")

    contexto_final = ""
    if chain:
        try:
            contexto_final = gerar_contexto_para_relatorio(chain)
        except Exception: pass

    if not contexto_final:
        contexto_final = "\n\n".join(t for t in textos_rag if t and isinstance(t, str))[:12000]

    prompt = sanitizar_texto(gerar_prompt_avaliacao(request.nome_solucao, request.fontes or [], contexto_final))
    historico = historico_conversas.setdefault(request.session_id, [])
    historico.append({"role": "user", "content": prompt})

    try:
        response = await client.chat.completions.create(model=model, messages=historico, max_tokens=6000, temperature=0.2)
        resultado = response.choices[0].message.content
    except Exception as e:
        logger.error(f"Erro IA: {e}")
        raise HTTPException(status_code=502, detail="Erro na geração da IA")

    historico.append({"role": "assistant", "content": resultado})
    historico_conversas[request.session_id] = historico[-MAX_HISTORY:]

    save_session_data(request.session_id, {"resultado": resultado, "nome_solucao": request.nome_solucao, "fontes_originais": request.fontes})

    return AvaliacaoResponse(resultado=resultado, session_id=request.session_id, timestamp=datetime.now())

@router.get("/ajuda", response_class=JSONResponse)
async def obter_ajuda():
    return {
        "boas_vindas": "Bem-vindo ao Auditor de Privacidade IA! Sou seu assistente especializado em conformidade e LGPD.",
        "descricao": "Utilizo IA generativa e navegação automatizada para auditar soluções. Posso ler seus arquivos PDF/Docx e também varrer sites em tempo real.",
        "passos": [
            "1. Inicie uma sessão enviando um nome de solução.",
            "2. (Opcional) Faça upload de documentos para análise contextual.",
            "3. Forneça URLs para extração dinâmica.",
            "4. Receba um relatório estruturado baseado em evidências reais."
        ],
        "frameworks": ["LGPD", "NIST Privacy Framework", "NIST AI RMF"],
        "dica": "Minha limpeza de dados remove ruídos como '' ou caracteres de escape para garantir precisão total."
    }

@router.post("/upload/{session_id}")
async def upload_arquivo(session_id: str, file: UploadFile = File(...), user_email: str = Depends(validar_token_jwt)):
    # Extrai texto de arquivos carregados (PDF/Docx/TXT)
    texto = extrair_texto_arquivo(file)
    if not texto:
        raise HTTPException(status_code=400, detail="Não foi possível extrair texto do arquivo.")
    
    # Armazena o texto na sessão para ser usado pelo avaliar_privacidade
    if session_id not in sessions_data:
        sessions_data[session_id] = {}
    
    # Acumula o texto se houver múltiplos uploads
    conteudo_anterior = sessions_data[session_id].get("conteudo_arquivo", "")
    sessions_data[session_id]["conteudo_arquivo"] = conteudo_anterior + "\n\n" + texto
    
    return {"status": "sucesso", "filename": file.filename}
from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks, status, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, validator
from typing import List, Dict, Optional
import os
import uuid
import logging
from datetime import datetime, timedelta
from pathlib import Path
import tempfile
from dotenv import load_dotenv

# ========================
# 🔧 CONFIGURAÇÕES
# ========================
_ = load_dotenv()
backend_dir = Path(__file__).parent
_ = load_dotenv(dotenv_path=backend_dir / ".env") or _
_ = load_dotenv(dotenv_path=backend_dir / ".venv" / ".env") or _


logging.basicConfig(
level=logging.INFO,
format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


USE_PROXY = os.getenv("USE_PROXY", "false").strip().lower() in {"1", "true", "yes", "on"}
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
MAX_FILE_SIZE = 10 * 1024 * 1024 # 10MB
ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt"}
TEMP_DIR = Path(tempfile.gettempdir()) / "ai_privacy_evaluations"
TEMP_DIR.mkdir(exist_ok=True)

client = None
MODEL = None

try:
    if USE_PROXY and OPENAI_API_KEY:
        from openai import OpenAI
        client = OpenAI(
            base_url="https://proxy.dta.totvs.ai",
            api_key=OPENAI_API_KEY
        )
        MODEL = "claude-3-7-sonnet"
    else:
        effective_key = ANTHROPIC_API_KEY or OPENAI_API_KEY
        if effective_key:
            from anthropic import Anthropic
            client = Anthropic(api_key=effective_key)
            MODEL = "claude-3-sonnet-20240229"
except Exception as e:
    logger.error(f"Falha ao inicializar cliente de IA: {e}.")
    client = None
    MODEL = None

def ensure_client_or_raise():
    if client is None or MODEL is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Cliente de IA não inicializado. Verifique suas variáveis de ambiente: "
                "USE_PROXY, OPENAI_API_KEY e/ou ANTHROPIC_API_KEY."
            ),
        )

# ========================
# 🤖 INICIALIZAÇÃO DO CLIENTE IA
# ========================
client = None
MODEL = None

def initialize_ai_client():
    """Inicializa o cliente de IA de forma segura"""
    global client, MODEL
    
    logger.info("=== INICIALIZANDO CLIENTE IA ===")
    logger.info(f"USE_PROXY: {USE_PROXY}")
    logger.info(f"OPENAI_API_KEY configurada: {bool(OPENAI_API_KEY)}")
    logger.info(f"OPENAI_API_KEY (primeiros 10 chars): {OPENAI_API_KEY[:10] if OPENAI_API_KEY else 'None'}...")
    
    if not OPENAI_API_KEY:
        logger.error("❌ OPENAI_API_KEY não encontrada!")
        logger.error("Verifique se existe o arquivo .env com a chave:")
        logger.error("OPENAI_API_KEY=sua_chave_aqui")
        return False
    
    try:
        if USE_PROXY:
            logger.info("🔄 Inicializando cliente via Proxy TOTVS...")
            
            # CORREÇÃO 1: Importar openai corretamente
            try:
                logger.info("📦 Importando biblioteca openai...")
                import openai
                logger.info(f"✅ Biblioteca OpenAI importada com sucesso. Versão: {getattr(openai, '__version__', 'desconhecida')}")
            except ImportError as import_error:
                logger.error("❌ Biblioteca 'openai' não encontrada!")
                logger.error("Execute: pip install openai")
                logger.error(f"Erro de importação: {import_error}")
                return False
            
            # CORREÇÃO 2: Configurar cliente com headers corretos se necessário
            try:
                logger.info("🔧 Criando cliente OpenAI...")
                client = openai.OpenAI(
                    base_url="https://proxy.dta.totvs.ai",
                    api_key=OPENAI_API_KEY,
                    # Adicionar timeout para evitar travamentos
                    timeout=60.0
                )
                logger.info("✅ Cliente OpenAI criado com sucesso!")
                
                # CORREÇÃO 3: Verificar modelo disponível na proxy TOTVS
                MODEL = "claude-3-5-sonnet"  # Modelo mais recente
                logger.info(f"🎯 Modelo definido: {MODEL}")
                logger.info(f"🌐 Base URL: https://proxy.dta.totvs.ai")
                
                # CORREÇÃO 4: Teste de conectividade mais robusto
                try:
                    logger.info("🧪 Testando conectividade com o modelo...")
                    test_response = client.chat.completions.create(
                        model=MODEL,
                        messages=[{"role": "user", "content": "Teste de conectividade. Responda apenas 'OK'."}],
                        max_tokens=10,
                        temperature=0.1,
                    )
                    response_text = test_response.choices[0].message.content.strip()
                    logger.info(f"✅ Teste de conectividade bem-sucedido: {response_text}")
                    logger.info("✅ Cliente IA totalmente inicializado!")
                    return True
                    
                except Exception as test_error:
                    logger.error(f"❌ Teste de conectividade falhou: {test_error}")
                    logger.error(f"Tipo do erro: {type(test_error).__name__}")
                    logger.error("Possíveis causas:")
                    logger.error("1. API Key inválida ou expirada")
                    logger.error("2. Proxy TOTVS indisponível")
                    logger.error("3. Modelo não suportado pela proxy")
                    logger.error("4. Problemas de rede/firewall")
                    
                    # Tentar modelos alternativos
                    alternative_models = ["claude-3-sonnet", "claude-3-7-sonnet", "gpt-4", "gpt-3.5-turbo"]
                    for alt_model in alternative_models:
                        try:
                            logger.info(f"🔄 Testando modelo alternativo: {alt_model}")
                            test_response = client.chat.completions.create(
                                model=alt_model,
                                messages=[{"role": "user", "content": "OK"}],
                                max_tokens=5,
                                temperature=0.1,
                            )
                            MODEL = alt_model
                            logger.info(f"✅ Modelo alternativo {alt_model} funcionando!")
                            return True
                        except Exception as alt_error:
                            logger.warning(f"⚠️ Modelo {alt_model} também falhou: {alt_error}")
                            continue
                    
                    logger.error("❌ Todos os modelos testados falharam")
                    return False
                
            except Exception as client_error:
                logger.error(f"❌ Erro ao criar cliente OpenAI: {client_error}")
                logger.error(f"Tipo do erro: {type(client_error).__name__}")
                return False
            
        else:
            logger.info("🔄 Inicializando cliente Anthropic direto...")
            try:
                logger.info("📦 Importando biblioteca anthropic...")
                from anthropic import Anthropic
                logger.info("✅ Biblioteca Anthropic importada!")
                
                client = Anthropic(api_key=OPENAI_API_KEY)
                MODEL = "claude-3-sonnet-20240229"
                
                logger.info(f"✅ Cliente Anthropic inicializado!")
                logger.info(f"🎯 Modelo: {MODEL}")
                return True
                
            except ImportError:
                logger.error("❌ Biblioteca 'anthropic' não instalada. Execute: pip install anthropic")
                return False
                
    except Exception as e:
        logger.error(f"❌ Falha ao inicializar cliente de IA: {e}")
        logger.error(f"Tipo do erro: {type(e).__name__}")
        logger.error(f"Detalhes: {str(e)}")
        return False

# ========================
# 🚀 INICIALIZAÇÃO DA API
# ========================
app = FastAPI(
    title="API de Avaliação de Soluções de IA",
    description="Sistema de avaliação de privacidade e segurança para soluções de IA",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000", 
        "http://127.0.0.1:3000", 
        "http://localhost:5173", 
        "http://127.0.0.1:5173",
        "http://localhost:8080",
        "http://127.0.0.1:8080"
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# ========================
# 📋 MODELOS PYDANTIC
# ========================
class AvaliacaoRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    nome_solucao: str = Field(..., min_length=1, max_length=200)
    fontes: List[str] = Field(..., min_items=1)

    @validator('fontes')
    def validate_fontes(cls, v):
        if not v or all(not fonte.strip() for fonte in v):
            raise ValueError("Pelo menos uma fonte válida é obrigatória")
        return [fonte.strip() for fonte in v if fonte.strip()]

class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    pergunta: str = Field(..., min_length=1, max_length=1000)

class AvaliacaoResponse(BaseModel):
    resultado: str
    session_id: str
    timestamp: datetime
    tokens_utilizados: Optional[int] = None

class ChatResponse(BaseModel):
    resposta: str
    session_id: str
    timestamp: datetime
    historico_resumido: Optional[List[Dict[str, str]]] = None

class ErrorResponse(BaseModel):
    detail: str
    error_code: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.now)

class HealthResponse(BaseModel):
    status: str
    timestamp: datetime = Field(default_factory=datetime.now)
    version: str = "2.0.0"
    api_key_configured: bool
    ai_client_initialized: bool
    model_name: Optional[str] = None

# ========================
# 💾 ARMAZENAMENTO EM MEMÓRIA
# ========================
historico_conversas: Dict[str, List[Dict[str, str]]] = {}
sessions_data: Dict[str, Dict] = {}

# ========================
# 🔧 FUNÇÕES AUXILIARES
# ========================
def ensure_client_or_raise():
    """Verifica se o cliente IA está disponível"""
    if client is None or MODEL is None:
        logger.error("Cliente IA não está inicializado!")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, 
            detail="Serviço de IA indisponível. Verifique a configuração da API Key."
        )

def save_session_data(session_id: str, data: Dict):
    """Salva dados da sessão"""
    sessions_data[session_id] = {
        **sessions_data.get(session_id, {}), 
        **data, 
        "last_updated": datetime.now()
    }

def validate_session(session_id: str) -> bool:
    """Valida se a sessão existe"""
    return session_id in historico_conversas

def gerar_prompt_avaliacao(nome_solucao: str, fontes: List[str]) -> str:
    """Gera o prompt para avaliação de privacidade"""
    fontes_numeradas = "\n".join([f"{i+1}. {fonte}" for i, fonte in enumerate(fontes)])
    
    return f"""
Você é um especialista sênior em privacidade de dados, segurança da informação e conformidade regulatória.
Sua tarefa é realizar uma análise técnica detalhada da solução de IA **{nome_solucao}** baseada nas fontes fornecidas.

### 📋 Fontes da Avaliação:
{fontes_numeradas}

Por favor, estruture sua análise seguindo EXATAMENTE o formato abaixo:

### 1. 📝 INFORMAÇÕES BÁSICAS
- **Nome da Solução:** {nome_solucao}
- **Fornecedor/Desenvolvedor:** [Identifique a partir das fontes]
- **Finalidade Principal:** [Descreva o propósito da solução]
- **Tipos de Dados Processados:** [Pessoais, sensíveis, biométricos, etc.]
- **Localização do Processamento:** [Onde os dados são processados]
- **Subprocessadores Identificados:** [Liste terceiros envolvidos]

### 2. 🔒 ANÁLISE PRIVACY BY DESIGN
Avalie cada princípio:
- **Minimização de Dados:** [Como a solução implementa coleta mínima]
- **Finalidade e Proporcionalidade:** [Análise do uso adequado dos dados]
- **Retenção e Descarte:** [Políticas de armazenamento e exclusão]
- **Pseudonimização/Anonimização:** [Técnicas de proteção implementadas]
- **Transparência e Consentimento:** [Como o usuário é informado e consente]
- **Controle do Usuário:** [Direitos de acesso, correção, exclusão]
- **Auditoria e Logs:** [Rastreabilidade das operações]

### 3. 📊 NIST PRIVACY FRAMEWORK
Monte uma tabela com avaliação das subcategorias:

| Subcategoria | Descrição | Aderência | Justificativa |
|--------------|-----------|-----------|---------------|
| CT.DP-P1 | Minimização de dados | ⚫/🟡/🔴 | [Explique] |
| CT.DP-P2 | Qualidade dos dados | ⚫/🟡/🔴 | [Explique] |
| CT.DP-P6 | Retenção de dados | ⚫/🟡/🔴 | [Explique] |
| GV.PR-P1 | Política de privacidade | ⚫/🟡/🔴 | [Explique] |
| ID.RA-P4 | Avaliação de riscos | ⚫/🟡/🔴 | [Explique] |
| CM.AW-P3 | Conscientização | ⚫/🟡/🔴 | [Explique] |

Legenda: ⚫ = Alto compliance | 🟡 = Compliance parcial | 🔴 = Baixo compliance

### 4. 🤖 NIST AI RISK MANAGEMENT FRAMEWORK
Avalie cada função:
- **GOVERN (Governança):** [Estruturas de governança de IA identificadas]
- **MAP (Mapeamento):** [Como os riscos de IA são identificados e categorizados]
- **MEASURE (Medição):** [Métricas e indicadores de performance e risco]
- **MANAGE (Gerenciamento):** [Controles e mitigações implementados]

### 5. ⚠️ MATRIZ DE RISCOS IDENTIFICADOS

| Risco | Criticidade | Probabilidade | Impacto | Controles Atuais | Recomendações |
|-------|-------------|---------------|---------|------------------|---------------|
| [Risco 1] | 🔴/🟡/🟢 | Alta/Média/Baixa | Alto/Médio/Baixo | [Descreva] | [Sugira] |
| [Risco 2] | 🔴/🟡/🟢 | Alta/Média/Baixa | Alto/Médio/Baixo | [Descreva] | [Sugira] |

### 6. 📄 RECOMENDAÇÕES CONTRATUAIS
- **Cláusulas de Auditoria:** [Detalhes específicos]
- **Notificação de Incidentes:** [Prazos e procedimentos]
- **Responsabilidade Solidária:** [Definições claras]
- **Registro de Operações:** [Logs obrigatórios]
- **Transferência Internacional:** [Cláusulas SCC se aplicável]
- **Subprocessamento:** [Controles e aprovações]

### 7. ✅ CONCLUSÃO E PARECER FINAL
**Status da Avaliação:** [APROVADA / APROVADA COM RESSALVAS / REPROVADA]

**Justificativa:** [Fundamente sua decisão com base na análise]

**Próximos Passos:** [Ações recomendadas]

**Prazo para Reavaliação:** [Quando revisitar esta análise]
"""

def cleanup_old_sessions():
    """Remove sessões antigas (mais de 24h)"""
    cutoff_time = datetime.now() - timedelta(hours=24)
    sessions_to_remove = []
    
    for session_id, data in list(sessions_data.items()):
        if data.get("last_updated", datetime.now()) < cutoff_time:
            sessions_to_remove.append(session_id)
    
    for session_id in sessions_to_remove:
        historico_conversas.pop(session_id, None)
        sessions_data.pop(session_id, None)
        logger.info(f"Sessão {session_id} removida por inatividade")

def generate_pdf_content(session_id: str, resultado: str) -> bytes:
    """Gera conteúdo PDF da avaliação"""
    try:
        content = f"""
RELATÓRIO DE AVALIAÇÃO DE PRIVACIDADE
=====================================

Sessão: {session_id}
Data: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}

{resultado}

=====================================
Gerado pela API de Avaliação de IA
"""
        return content.encode('utf-8')
    except Exception as e:
        logger.error(f"Erro ao gerar PDF: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erro ao gerar PDF"
        )

# ========================
# 🏥 HEALTH CHECKS
# ========================
@app.get("/", response_model=HealthResponse)
def health_check():
    """Health check básico"""
    return HealthResponse(
        status="healthy",
        api_key_configured=bool(OPENAI_API_KEY),
        ai_client_initialized=bool(client and MODEL),
        model_name=MODEL
    )

@app.get("/health", response_model=HealthResponse)
def detailed_health():
    """Health check detalhado"""
    return HealthResponse(
        status="healthy" if (client and MODEL) else "degraded",
        api_key_configured=bool(OPENAI_API_KEY),
        ai_client_initialized=bool(client and MODEL),
        model_name=MODEL
    )

@app.get("/debug/config")
def debug_config():
    """Debug das configurações (apenas para desenvolvimento)"""
    return {
        "USE_PROXY": USE_PROXY,
        "api_key_configured": bool(OPENAI_API_KEY),
        "api_key_preview": OPENAI_API_KEY[:10] + "..." if OPENAI_API_KEY else None,
        "client_initialized": bool(client),
        "model_name": MODEL,
        "temp_dir": str(TEMP_DIR),
        "temp_dir_exists": TEMP_DIR.exists(),
        "python_path": str(Path(__file__).parent),
        "env_files_checked": [
            str(Path(__file__).parent / ".env"),
            str(Path(__file__).parent.parent / ".env"),
            ".env"
        ]
    }

# ========================
# 📊 ENDPOINTS DE STATUS
# ========================
@app.get("/status/sessions")
def get_sessions_status():
    """Status das sessões ativas"""
    return jsonable_encoder({
        "total_sessions": len(sessions_data),
        "active_conversations": len(historico_conversas),
        "ai_client_status": "initialized" if client else "not_initialized",
        "model_name": MODEL,
        "timestamp": datetime.now()
    })

# ========================
# 🔍 ENDPOINT PRINCIPAL DE AVALIAÇÃO
# ========================
@app.post("/avaliar_privacidade", response_model=AvaliacaoResponse)
async def avaliar_privacidade(request: AvaliacaoRequest, background_tasks: BackgroundTasks):
    """Realiza avaliação de privacidade e segurança de uma solução de IA"""
    try:
        # Verificar se o cliente está disponível
        ensure_client_or_raise()
        
        logger.info(f"🚀 Iniciando avaliação para sessão: {request.session_id}")
        logger.info(f"📝 Solução: {request.nome_solucao}")
        logger.info(f"📚 Fontes: {len(request.fontes)}")
        
        # Limpeza em background
        background_tasks.add_task(cleanup_old_sessions)
        
        # Gerar prompt
        prompt = gerar_prompt_avaliacao(request.nome_solucao, request.fontes)
        
        # Inicializar histórico
        historico = historico_conversas.setdefault(request.session_id, [])
        historico.append({"role": "user", "content": prompt})
        
        # Salvar dados da sessão
        save_session_data(request.session_id, {
            "nome_solucao": request.nome_solucao,
            "fontes": request.fontes,
            "created_at": datetime.now()
        })
        
        # Fazer requisição para IA
        tokens_used = None
        resultado = ""
        
        try:
            logger.info(f"🤖 Enviando requisição para {MODEL}...")
            
            if USE_PROXY:
                response = client.chat.completions.create(
                    model=MODEL,
                    messages=[
                        {"role": "system", "content": "Você é um especialista em privacidade e segurança de dados com ampla experiência em LGPD, GDPR, NIST Privacy Framework e NIST AI Risk Management Framework."}
                    ] + historico,
                    max_tokens=8000,
                    temperature=0.2,
                )
                resultado = response.choices[0].message.content
                tokens_used = getattr(response, 'usage', None) and getattr(response.usage, 'total_tokens', None)
                
                logger.info(f"✅ Resposta recebida. Tokens utilizados: {tokens_used}")
                
            else:
                response = client.messages.create(
                    model=MODEL,
                    max_tokens=8000,
                    temperature=0.2,
                    messages=historico,
                )
                if hasattr(response, 'content') and isinstance(response.content, (list, tuple)):
                    resultado = response.content[0].text
                else:
                    resultado = getattr(response, 'text', str(response))
                
                logger.info(f"✅ Resposta recebida do Anthropic")
                
        except Exception as e:
            logger.error(f"❌ Erro na chamada ao cliente IA: {e}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, 
                detail=f"Erro no serviço de IA: {str(e)}"
            )
        
        # Salvar resposta no histórico
        historico.append({"role": "assistant", "content": resultado})
        
        # Atualizar dados da sessão
        save_session_data(request.session_id, {
            "resultado": resultado,
            "completed_at": datetime.now()
        })
        
        logger.info(f"✅ Avaliação concluída para sessão: {request.session_id}")
        
        return AvaliacaoResponse(
            resultado=resultado,
            session_id=request.session_id,
            timestamp=datetime.now(),
            tokens_utilizados=tokens_used
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro na avaliação {request.session_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro interno: {str(e)}"
        )

# ========================
# 💬 ENDPOINT DE CHAT
# ========================
@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Chat contextual sobre a avaliação realizada"""
    try:
        ensure_client_or_raise()
        
        if not validate_session(request.session_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sessão não encontrada. Realize uma avaliação primeiro."
            )
        
        logger.info(f"💬 Chat iniciado para sessão: {request.session_id}")
        
        historico = historico_conversas.get(request.session_id, [])
        historico.append({"role": "user", "content": request.pergunta})
        
        try:
            if USE_PROXY:
                response = client.chat.completions.create(
                    model=MODEL,
                    messages=[
                        {"role": "system", "content": "Você é um assistente especializado em privacidade e segurança de dados. Responda de forma clara e objetiva com base no contexto da avaliação já realizada."}
                    ] + historico,
                    max_tokens=2000,
                    temperature=0.3,
                )
                resposta = response.choices[0].message.content
            else:
                response = client.messages.create(
                    model=MODEL,
                    max_tokens=2000,
                    temperature=0.3,
                    messages=historico,
                )
                if hasattr(response, 'content') and isinstance(response.content, (list, tuple)):
                    resposta = response.content[0].text
                else:
                    resposta = getattr(response, 'text', str(response))
                    
        except Exception as e:
            logger.error(f"❌ Erro no cliente IA (chat): {e}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, 
                detail=f"Erro no serviço de IA: {str(e)}"
            )
        
        # Salvar resposta
        historico.append({"role": "assistant", "content": resposta})
        
        # Manter apenas os últimos 20 exchanges para evitar contexto muito longo
        if len(historico) > 40:
            historico_conversas[request.session_id] = historico[-40:]
        
        logger.info(f"✅ Chat concluído para sessão: {request.session_id}")
        
        return ChatResponse(
            resposta=resposta,
            session_id=request.session_id,
            timestamp=datetime.now(),
            historico_resumido=historico[-10:]  # Últimas 5 trocas
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro no chat {request.session_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro no processamento do chat: {str(e)}"
        )

# ========================
# 📄 DOWNLOAD PDF
# ========================
@app.get("/download_pdf")
async def download_pdf(session_id: str):
    """Download do relatório em PDF"""
    try:
        if not validate_session(session_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sessão não encontrada"
            )
        
        session_data = sessions_data.get(session_id, {})
        resultado = session_data.get("resultado")
        
        if not resultado:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Avaliação não encontrada para esta sessão"
            )
        
        # Gerar PDF
        pdf_content = generate_pdf_content(session_id, resultado)
        
        # Salvar temporariamente
        pdf_path = TEMP_DIR / f"avaliacao_{session_id}.txt"
        with open(pdf_path, "wb") as f:
            f.write(pdf_content)
        
        logger.info(f"📄 PDF gerado para sessão: {session_id}")
        
        return FileResponse(
            path=pdf_path,
            filename=f"avaliacao_privacidade_{session_id[:8]}.txt",
            media_type="text/plain"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro ao gerar PDF para {session_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erro ao gerar PDF"
        )

# ========================
# 📁 UPLOAD DE ARQUIVOS
# ========================
@app.post("/upload_files/{session_id}")
async def upload_files(session_id: str, files: List[UploadFile] = File(...)):
    """Upload de documentos para análise"""
    try:
        if not files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Nenhum arquivo enviado"
            )
        
        uploaded_files = []
        
        for file in files:
            # Ler conteúdo do arquivo
            content = await file.read()
            size = len(content)
            
            # Validar tamanho
            if size > MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Arquivo {file.filename} excede o tamanho máximo de 10MB"
                )
            
            # Validar extensão
            file_ext = Path(file.filename).suffix.lower()
            if file_ext not in ALLOWED_EXTENSIONS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Tipo de arquivo {file_ext} não permitido"
                )
            
            # Salvar arquivo
            file_path = TEMP_DIR / f"{session_id}_{uuid.uuid4()}{file_ext}"
            
            with open(file_path, "wb") as f:
                f.write(content)
            
            uploaded_files.append({
                "filename": file.filename,
                "size": size,
                "path": str(file_path),
                "content_type": file.content_type
            })
        
        # Salvar informações dos arquivos na sessão
        save_session_data(session_id, {
            "uploaded_files": uploaded_files
        })
        
        logger.info(f"📁 Upload concluído para sessão {session_id}: {len(uploaded_files)} arquivo(s)")
        
        return jsonable_encoder({
            "message": "Upload concluído com sucesso",
            "files_uploaded": len(uploaded_files),
            "files": [{"filename": f["filename"], "size": f["size"]} for f in uploaded_files]
        })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro no upload para {session_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erro no processamento do upload"
        )

# ========================
# 🗑️ LIMPEZA DE SESSÃO
# ========================
@app.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """Remove uma sessão específica"""
    try:
        if session_id not in sessions_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sessão não encontrada"
            )
        
        # Remove dados da memória
        historico_conversas.pop(session_id, None)
        session_data = sessions_data.pop(session_id, {})
        
        # Remove arquivos temporários se existirem
        uploaded_files = session_data.get("uploaded_files", [])
        for file_info in uploaded_files:
            try:
                file_path = Path(file_info.get("path", ""))
                if file_path.exists():
                    file_path.unlink()
                    logger.info(f"🗑️ Arquivo removido: {file_path}")
            except Exception as cleanup_error:
                logger.warning(f"⚠️ Erro ao remover arquivo: {cleanup_error}")
        
        logger.info(f"🗑️ Sessão {session_id} removida com sucesso")
        
        return jsonable_encoder({
            "message": "Sessão removida com sucesso",
            "session_id": session_id,
            "files_removed": len(uploaded_files)
        })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro ao remover sessão {session_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erro ao remover sessão"
        )

# ========================
# 🔄 REINICIALIZAÇÃO DO CLIENTE IA
# ========================
@app.post("/reinitialize_ai")
async def reinitialize_ai_client():
    """Endpoint para forçar reinicialização do cliente IA"""
    global client, MODEL
    
    logger.info("🔄 Forçando reinicialização do cliente IA...")
    
    # Reset das variáveis globais
    client = None
    MODEL = None
    
    # Reinicializar
    success = initialize_ai_client()
    
    status_msg = "Cliente IA reinicializado com sucesso" if success else "Falha na reinicialização do cliente IA"
    logger.info(f"{'✅' if success else '❌'} {status_msg}")
    
    return jsonable_encoder({
        "success": success,
        "message": status_msg,
        "client_initialized": bool(client),
        "model_name": MODEL,
        "timestamp": datetime.now()
    })

# ========================
# 🔧 ENDPOINT DE TESTE DE CONEXÃO
# ========================
@app.post("/test_ai_connection")
async def test_ai_connection():
    """Testa a conexão com o serviço de IA"""
    try:
        ensure_client_or_raise()
        
        logger.info("🧪 Testando conexão com o serviço de IA...")
        
        test_messages = [{"role": "user", "content": "Teste de conectividade. Responda apenas 'Conexão OK'."}]
        
        if USE_PROXY:
            response = client.chat.completions.create(
                model=MODEL,
                messages=test_messages,
                max_tokens=50,
                temperature=0.1,
            )
            result = response.choices[0].message.content.strip()
            tokens_used = getattr(response.usage, 'total_tokens', None) if hasattr(response, 'usage') else None
        else:
            response = client.messages.create(
                model=MODEL,
                max_tokens=50,
                temperature=0.1,
                messages=test_messages,
            )
            if hasattr(response, 'content') and isinstance(response.content, (list, tuple)):
                result = response.content[0].text
            else:
                result = getattr(response, 'text', str(response))
            tokens_used = None
        
        logger.info(f"✅ Teste de conexão bem-sucedido: {result}")
        
        return jsonable_encoder({
            "success": True,
            "message": "Conexão com IA estabelecida com sucesso",
            "response": result,
            "model_used": MODEL,
            "tokens_used": tokens_used,
            "timestamp": datetime.now()
        })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro no teste de conexão: {e}")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=jsonable_encoder({
                "success": False,
                "message": f"Falha no teste de conexão: {str(e)}",
                "error_type": type(e).__name__,
                "timestamp": datetime.now()
            })
        )

# ========================
# 🚀 INICIALIZAR CLIENTE AQUI (ANTES DOS EVENTOS)
# ========================
# Inicializar cliente na importação do módulo
ai_initialized = initialize_ai_client()

if not ai_initialized:
    logger.error("🚨 ATENÇÃO: Cliente de IA não foi inicializado!")
    logger.error("A API será iniciada, mas os endpoints de avaliação não funcionarão.")
    logger.error("💡 Verifique:")
    logger.error("1. Se o arquivo .env existe e contém OPENAI_API_KEY")
    logger.error("2. Se a biblioteca 'openai' está instalada: pip install openai")
    logger.error("3. Se a API Key é válida")
    logger.error("4. Se o proxy TOTVS está disponível")
else:
    logger.info("✅ Cliente de IA inicializado com sucesso!")

# ========================
# 🚀 STARTUP EVENT
# ========================
@app.on_event("startup")
async def startup_event():
    """Evento executado no startup da aplicação"""
    logger.info("🚀 API de Avaliação de IA iniciada")
    logger.info(f"📁 Diretório temporário: {TEMP_DIR}")
    logger.info(f"🤖 Modelo IA: {MODEL}")
    logger.info(f"🔧 Usando Proxy TOTVS: {USE_PROXY}")
    logger.info(f"🔑 API Key configurada: {bool(OPENAI_API_KEY)}")
    
    if not client:
        logger.warning("⚠️ Cliente IA não foi inicializado no startup!")
        logger.info("💡 Use o endpoint /reinitialize_ai para tentar novamente")
        
        # Tentar inicializar novamente no startup
        logger.info("🔄 Tentando reinicializar cliente IA no startup...")
        global ai_initialized
        ai_initialized = initialize_ai_client()
        
        if ai_initialized:
            logger.info("✅ Cliente IA inicializado com sucesso no startup!")
        else:
            logger.error("❌ Falha na inicialização do cliente IA no startup")
    else:
        logger.info("✅ Cliente IA já estava inicializado!")

# ========================
# 🛑 SHUTDOWN EVENT
# ========================
@app.on_event("shutdown")
async def shutdown_event():
    """Evento executado no shutdown da aplicação"""
    logger.info("🛑 Encerrando API de Avaliação de IA...")
    
    # Limpar arquivos temporários
    try:
        import shutil
        if TEMP_DIR.exists():
            shutil.rmtree(TEMP_DIR)
            logger.info("🧹 Arquivos temporários removidos")
    except Exception as e:
        logger.warning(f"⚠️ Erro ao limpar arquivos temporários: {e}")
    
    logger.info("✅ API encerrada com sucesso")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api_avaliacao:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
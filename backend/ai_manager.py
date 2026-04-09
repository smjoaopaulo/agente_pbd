import asyncio
from openai import AsyncOpenAI
from config import logger, USE_PROXY, OPENAI_API_KEY, MODEL_NAME
from fastapi import HTTPException, status
import httpx
import os

# Variáveis globais
client = None
MODEL = None
ai_initialized = False
_ai_init_lock = asyncio.Lock()

async def initialize_ai_client():
    """Inicializa o cliente de IA via Gateway TOTVS (Async)"""
    global client, MODEL, ai_initialized
    
    client = None
    MODEL = None
    ai_initialized = False 
    
    logger.info("=== INICIALIZANDO VIA GATEWAY TOTVS (ASYNC) ===")
    
    # URL do Gateway TOTVS (Garanta que está no seu .env ou config)
    TOTVS_BASE_URL = os.getenv("TOTVS_BASE_URL", "https://proxy.dta.totvs.ai/v1")
    
    if not OPENAI_API_KEY:
        logger.error("❌ TOTVS_API_KEY (OPENAI_API_KEY) não encontrada.")
        return False
    
    try:
        # 1. Inicializa o cliente Assíncrono da OpenAI apontando para a TOTVS
        # O verify=False é usado se o certificado do proxy interno for auto-assinado
        http_client = httpx.AsyncClient(verify=False) 

        client = AsyncOpenAI(
            base_url=TOTVS_BASE_URL,
            api_key=OPENAI_API_KEY,
            http_client=http_client,
            timeout=60.0
        )
        
        MODEL = MODEL_NAME
        
        # 2. Configurações de rastreamento (Se seu ambiente suportar essas funções)
        try:
            # set_default_openai_client(client=client, use_for_tracing=False)
            # set_tracing_disabled(disabled=True)
            logger.info("📡 Configurações de tracing aplicadas.")
        except NameError:
            logger.warning("⚠️ Funções de set_default/tracing não definidas, pulando...")

        # 3. Teste de Conexão Real (Importante para validar a chave no início)
        await client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": "OK"}],
            max_tokens=1
        )
        
        ai_initialized = True
        logger.info(f"✅ Cliente Gateway TOTVS inicializado com sucesso! Modelo: {MODEL}")
        return True

    except Exception as e:
        logger.error(f"❌ Erro na inicialização via Gateway: {e}")
        ai_initialized = False
        return False

async def ensure_client_ready_or_raise():
    """Garante inicialização do cliente IA em ambientes serverless."""
    global ai_initialized, client, MODEL
    if ai_initialized and client is not None and MODEL is not None:
        return

    async with _ai_init_lock:
        if ai_initialized and client is not None and MODEL is not None:
            return
        success = await initialize_ai_client()
        if not success or client is None or MODEL is None:
            logger.error("❌ Cliente IA indisponível após tentativa de inicialização.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Serviço de IA indisponível. Verifique as chaves e o proxy."
            )

# --- FUNÇÕES AUXILIARES DE ESTADO ---

def ensure_client_or_raise():
    """Verifica se o cliente IA está disponível e levanta erro 503 se não estiver"""
    global ai_initialized, client, MODEL
    if not ai_initialized or client is None or MODEL is None:
        logger.error("❌ Tentativa de uso, mas o Cliente IA não está inicializado!")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, 
            detail="Serviço de IA indisponível. Verifique as chaves e o proxy."
        )

def is_ai_ready():
    """Retorna o status booleano da inicialização"""
    global ai_initialized
    return ai_initialized

def get_model():
    """Retorna o nome do modelo ativo""" 
    global MODEL
    return MODEL if MODEL else "Não inicializado"

def get_client():
    """Retorna a instância do cliente (OpenAI ou AsyncOpenAI)"""
    global client
    return client
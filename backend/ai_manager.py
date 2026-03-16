import openai
from openai import AsyncOpenAI
from config import logger, USE_PROXY, OPENAI_API_KEY, MODEL_NAME
from fastapi import HTTPException, status
import httpx
import os

# Variáveis globais
client = None
MODEL = None
ai_initialized = False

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

# As outras funções (get_client, is_ai_ready) permanecem iguais
def get_client():
    return client

def get_model():
    return MODEL
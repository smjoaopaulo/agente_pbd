import openai
from config import logger, USE_PROXY, OPENAI_API_KEY, ANTHROPIC_API_KEY
from fastapi import HTTPException, status
import httpx

# Variáveis globais
client = None
MODEL = None
ai_initialized = False

def initialize_ai_client():
    """Inicializa o cliente de IA de forma segura"""
    global client, MODEL, ai_initialized  # <--- Adicionado ai_initialized aqui
    
    # Reset de estado para tentativa de inicialização
    client = None
    MODEL = None
    ai_initialized = False 
    
    logger.info("=== INICIALIZANDO CLIENTE IA ===")
    
    # Importação dentro da função para evitar problemas de dependência circular
    from config import MODEL_NAME 
    
    if USE_PROXY:
        effective_key = OPENAI_API_KEY
    else:
        effective_key = ANTHROPIC_API_KEY if ANTHROPIC_API_KEY else OPENAI_API_KEY
        
    if not effective_key:
        logger.error("❌ Nenhuma API Key válida encontrada.")
        return False
    
    try:
        if USE_PROXY:
            logger.info("🔄 Inicializando cliente OpenAI via Proxy TOTVS...")
            try:
                base_url_proxy = "https://proxy.dta.totvs.ai"
                http_client = httpx.Client(verify=False)

                client = openai.OpenAI(
                    base_url=base_url_proxy,
                    api_key=effective_key,
                    timeout=60.0,
                    http_client=http_client
                )
                
                # Usa o modelo definido no seu .env/config.py
                MODEL = MODEL_NAME 
                
                # Teste rápido opcional (pode ser comentado se o proxy for lento)
                client.chat.completions.create(
                    model=MODEL,
                    messages=[{"role": "user", "content": "OK"}],
                    max_tokens=1,
                    temperature=0.1,
                )
                
                ai_initialized = True # <--- Crucial para o status healthy
                logger.info(f"✅ Cliente Proxy inicializado! Modelo: {MODEL}")
                return True
            except Exception as e:
                logger.error(f"❌ Falha Proxy: {e}")
                return False

        elif ANTHROPIC_API_KEY and effective_key == ANTHROPIC_API_KEY:
            from anthropic import Anthropic
            client = Anthropic(api_key=ANTHROPIC_API_KEY, timeout=60.0)
            MODEL = "claude-3-sonnet-20240229"
            ai_initialized = True # <--- Adicionado
            logger.info("✅ Cliente Anthropic Direto inicializado!")
            return True

        elif OPENAI_API_KEY:
            client = openai.OpenAI(api_key=OPENAI_API_KEY, timeout=60.0)
            MODEL = MODEL_NAME # <--- Usa a variável do config
            ai_initialized = True 
            logger.info(f"✅ Cliente OpenAI Direto inicializado!")
            return True

    except Exception as e:
        logger.error(f"❌ Erro fatal na inicialização IA: {e}")
        ai_initialized = False
        return False
    
    return False

def ensure_client_or_raise():
    """Verifica se o cliente IA está disponível"""
    global ai_initialized
    if not ai_initialized or client is None or MODEL is None:
        logger.error("Cliente IA não está inicializado!")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, 
            detail="Serviço de IA indisponível."
        )

def is_ai_ready():
    """Retorna se o cliente de IA foi inicializado com sucesso"""
    global ai_initialized
    return ai_initialized

def get_model():
    """Retorna o nome do modelo sendo utilizado""" 
    global MODEL
    return MODEL if MODEL else "Não inicializado"

def get_client():
    return client
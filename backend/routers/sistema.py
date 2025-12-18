from fastapi import APIRouter
from datetime import datetime
from fastapi.encoders import jsonable_encoder
from ai_manager import initialize_ai_client, get_client, get_model, ensure_client_or_raise, ai_initialized
from schemas import HealthResponse
from memory_storage import sessions_data, historico_conversas
from config import USE_PROXY, OPENAI_API_KEY, ANTHROPIC_API_KEY, logger

router = APIRouter()

@router.get("/", response_model=HealthResponse)
@router.get("/health", response_model=HealthResponse)
def health_check():
    """Health check"""
    client = get_client()
    model = get_model()
    return HealthResponse(
        status="healthy" if ai_initialized and (client and model) else "degraded",
        api_key_configured=bool(OPENAI_API_KEY) or bool(ANTHROPIC_API_KEY),
        ai_client_initialized=ai_initialized and bool(client and model),
        model_name=model
    )

@router.get("/status/sessions")
def get_sessions_status():
    """Status das sessões ativas"""
    return jsonable_encoder({
        "total_sessions": len(sessions_data),
        "active_conversations": len(historico_conversas),
        "ai_client_status": "initialized" if get_client() else "not_initialized",
        "model_name": get_model(),
        "timestamp": datetime.now()
    })

@router.post("/reinitialize_ai")
async def reinitialize_ai_client_endpoint():
    """Força reinicialização da IA"""
    from ai_manager import initialize_ai_client
    # Nota: Em Python, modificar globais de outro módulo requer cuidado, 
    # mas initialize_ai_client já lida com 'global' internamente no módulo dele.
    success = initialize_ai_client()
    return {"success": success, "message": "Reinicializado"}

@router.get("/debug/config")
def debug_config():
    from config import TEMP_DIR
    return {
        "USE_PROXY": USE_PROXY,
        "api_key_configured": bool(OPENAI_API_KEY),
        "temp_dir": str(TEMP_DIR),
        "model": get_model()
    }
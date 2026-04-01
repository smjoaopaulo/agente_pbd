from fastapi import APIRouter, HTTPException, status
from datetime import datetime, timedelta
from fastapi.encoders import jsonable_encoder
from jose import jwt
from config import JWT_SECRET, ALGORITHM
from schemas import LoginRequest, LoginResponse, HealthResponse
from ai_manager import initialize_ai_client, get_client, get_model, ensure_client_or_raise, ai_initialized
from memory_storage import sessions_data, historico_conversas
from config import USE_PROXY, OPENAI_API_KEY, ANTHROPIC_API_KEY, logger

router = APIRouter()

# Credenciais fixas para demonstração (substitua por banco de dados em produção)
VALID_USERS = {
    "admin": "admin123",
    "user": "password"
}

@router.post("/login", response_model=LoginResponse)
def login(request: LoginRequest):
    """Autenticação de usuário"""
    if request.username not in VALID_USERS or VALID_USERS[request.username] != request.password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas"
        )
    
    # Criar token JWT
    expire = datetime.utcnow() + timedelta(hours=24)
    to_encode = {
        "email": request.username + "@example.com",  # Simular email
        "exp": expire
    }
    token = jwt.encode(to_encode, JWT_SECRET, algorithm=ALGORITHM)
    
    return LoginResponse(access_token=token, token_type="bearer")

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
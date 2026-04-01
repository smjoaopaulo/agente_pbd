from pydantic import BaseModel, Field, field_validator
from typing import List, Dict, Optional
from datetime import datetime

class AvaliacaoRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    nome_solucao: str = Field(..., min_length=1, max_length=200)
    fontes: List[str] = Field(..., min_length=1)

    @field_validator('fontes', mode='after')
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

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)

class LoginResponse(BaseModel):
    access_token: str
    token_type: str
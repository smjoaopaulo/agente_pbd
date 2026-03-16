import uvicorn
import shutil
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from config import logger, TEMP_DIR
import ai_manager
from ai_manager import initialize_ai_client
from routers import avaliacao, sistema

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("🚀 Inicializando API...")
    # A própria função já atualiza o estado interno do ai_manager
    await initialize_ai_client()
    
    if ai_manager.is_ai_ready():
        logger.info(f"✅ IA Pronta: {ai_manager.get_model()}")
    else:
        logger.error("❌ Falha na inicialização da IA no startup.")
        
    yield
    
    # Shutdown
    logger.info("🧹 Encerrando API e limpando arquivos temporários...")
    if TEMP_DIR.exists():
        try:
            shutil.rmtree(TEMP_DIR)
        except Exception as e:
            logger.error(f"Erro ao limpar TEMP_DIR: {e}")

app = FastAPI(
    title="API Avaliação IA",
    version="2.0.0",
    lifespan=lifespan
)

# Configuração de CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def health_check():
    ready = ai_manager.is_ai_ready()
    return {
        "status": "healthy" if ready else "degraded",
        "api_key_configured": True,
        "ai_client_initialized": ready,
        "model_name": ai_manager.get_model()
    }

# Rotas
app.include_router(sistema.router, tags=["Sistema"])
app.include_router(avaliacao.router, tags=["Avaliação"])

if __name__ == "__main__":
    # Reload=True é ótimo para dev, mas no Railway ele usa o comando do Dockerfile/Start
    uvicorn.run("main:app", host="0.0.0.0", port=8080, reload=True)
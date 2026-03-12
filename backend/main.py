import uvicorn
import shutil
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from config import logger, TEMP_DIR
import ai_manager
from routers import avaliacao, sistema

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("🚀 Inicializando API...")
    ai_manager.ai_initialized = ai_manager.initialize_ai_client()
    if ai_manager.ai_initialized:
        logger.info(f"IA Pronta: {ai_manager.get_model()}")
    else:
        logger.error("Falha na IA no startup.")
        
    yield
    
    # Shutdown
    logger.info("Encerrando API...")
    if TEMP_DIR.exists():
        shutil.rmtree(TEMP_DIR)

app = FastAPI(
    title="API Avaliação IA",
    version="2.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def health_check():
    return {
        "status": "healthy" if ai_manager.is_ai_ready() else "degraded",
        "api_key_configured": True,
        "ai_client_initialized": ai_manager.is_ai_ready(),
        "model_name": ai_manager.get_model()
    }

app.include_router(sistema.router, tags=["Sistema"])
app.include_router(avaliacao.router, tags=["Avaliação"])

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8080, reload=True)
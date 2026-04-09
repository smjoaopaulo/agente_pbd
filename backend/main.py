import os
import uvicorn
import shutil
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from config import logger, TEMP_DIR
import ai_manager
from ai_manager import initialize_ai_client
from routers import avaliacao, sistema

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("🚀 Inicializando API com Suporte a Autenticação...")
    # Inicializa o cliente da OpenAI/Anthropic
    await initialize_ai_client()
    
    if ai_manager.is_ai_ready():
        logger.info(f"✅ IA Pronta: {ai_manager.get_model()}")
    else:
        logger.error("❌ Falha na inicialização da IA no startup. Verifique a API Key.")
        
    yield
    
    # Shutdown
    logger.info("🧹 Encerrando API e limpando arquivos temporários...")
    if TEMP_DIR.exists():
        try:
            # Limpa o diretório de arquivos da Salesbud e outros uploads
            shutil.rmtree(TEMP_DIR)
            TEMP_DIR.mkdir(exist_ok=True) # Recria pasta limpa
        except Exception as e:
            logger.error(f"Erro ao limpar TEMP_DIR: {e}")

app = FastAPI(
    title="API Auditor de Privacidade IA",
    version="2.0.0",
    lifespan=lifespan
)

# Serve the frontend build when available in the container
static_dir = Path(__file__).resolve().parent / "frontend" / "dist"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_spa_root():
        return FileResponse(static_dir / "index.html")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        file_path = static_dir / full_path
        if file_path.exists() and file_path.is_file():
            return FileResponse(file_path)
        return FileResponse(static_dir / "index.html")

# ==========================================
# CONFIGURAÇÃO DE CORS (Essencial para o Frontend)
# ==========================================
app.add_middleware(
    CORSMiddleware,
    # No Railway, o "*" é aceitável, mas você pode colocar a URL do seu Front aqui
    allow_origins=["*"], 
    allow_credentials=True,
    # Permite todos os métodos (GET, POST, OPTIONS para o preflight do JWT)
    allow_methods=["*"],
    # Permite o header 'Authorization' vindo do seu App.tsx
    allow_headers=["*"],
)

@app.get("/health")
async def health_check():
    ready = ai_manager.is_ai_ready()
    return {
        "status": "healthy" if ready else "degraded",
        "api_key_configured": True,
        "ai_client_initialized": ready,
        "model_name": ai_manager.get_model(),
        "auth_enabled": True
    }

# Registro de Rotas
app.include_router(sistema.router, tags=["Sistema"])
app.include_router(avaliacao.router, tags=["Avaliação"])

if __name__ == "__main__":
    # O Railway injeta a porta na variável de ambiente PORT
    port = int(os.getenv("PORT", 8080))
    # reload=True deve ser usado apenas em ambiente de desenvolvimento
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
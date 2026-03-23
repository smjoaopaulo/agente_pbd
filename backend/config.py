import os
import logging
from pathlib import Path
from dotenv import load_dotenv
import tempfile

# Carregar variáveis de ambiente
_ = load_dotenv()
BASE_DIR = Path(__file__).parent
_ = load_dotenv(dotenv_path=BASE_DIR / ".env") or _
_ = load_dotenv(dotenv_path=BASE_DIR.parent / ".venv" / ".env") or _

# Configuração de Logs
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("api_avaliacao")

# Configurações Gerais
USE_PROXY = os.getenv("USE_PROXY", "false").strip().lower() in {"1", "true", "yes", "on"}
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o")
MODEL = os.getenv("MODEL", MODEL_NAME)

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt"}

TEMP_DIR = Path(tempfile.gettempdir()) / "ai_privacy_evaluations"
TEMP_DIR.mkdir(exist_ok=True)

# --- NOVA INSERÇÃO: CREDENCIAIS DE AUTENTICAÇÃO ---
API_USERNAME = os.getenv("API_USERNAME", "Privacidade")
API_PASSWORD = os.getenv("API_PASSWORD", "SuaSenhaSeguraAqui")
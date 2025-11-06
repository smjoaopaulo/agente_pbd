from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks, status, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, validator
from typing import List, Dict, Optional
import os
import uuid
import logging
from datetime import datetime, timedelta
from pathlib import Path
import tempfile
from dotenv import load_dotenv
import io
from io import BytesIO
import pypandoc
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
import re
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.platypus import Image, Spacer, PageBreak, Table, TableStyle, Paragraph, SimpleDocTemplate
from reportlab.platypus.flowables import HRFlowable
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm, inch
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT

def gerar_relatorio_pdf_formatado(session_id: str, nome_solucao: str, resultado: str) -> bytes:
    """Gera o relatório da avaliação em PDF, com formatação hierárquica e layout TOTVS."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=f"Relatório de Avaliação – {nome_solucao}",
    )

    # Criar estilos personalizados
    styles = getSampleStyleSheet()
    
    # Adicionar estilos customizados apenas se não existirem
    estilos_custom = {
        "TituloMain": {
            "fontSize": 16,
            "leading": 20,
            "alignment": TA_CENTER,
            "spaceAfter": 12,
            "fontName": "Helvetica-Bold"
        },
        "SubtituloCustom": {
            "fontSize": 11,
            "leading": 14,
            "alignment": TA_LEFT,
            "spaceAfter": 6,
            "fontName": "Helvetica"
        },
        "SecaoCustom": {
            "fontSize": 13,
            "leading": 16,
            "spaceBefore": 16,
            "spaceAfter": 10,
            "fontName": "Helvetica-Bold"
        },
        "SubsecaoCustom": {
            "fontSize": 11,
            "leading": 14,
            "spaceBefore": 10,
            "spaceAfter": 6,
            "fontName": "Helvetica-Bold"
        },
        "TextoCustom": {
            "fontSize": 10,
            "leading": 13,
            "alignment": TA_JUSTIFY,
            "spaceAfter": 6
        },
        "BulletCustom": {
            "fontSize": 10,
            "leading": 13,
            "leftIndent": 20,
            "spaceAfter": 4
        },
        "TopicoDestaque": {
            "fontSize": 10,
            "leading": 13,
            "leftIndent": 0,
            "spaceAfter": 6,
            "fontName": "Helvetica-Bold"
        },
        "TopicoItem": {
            "fontSize": 10,
            "leading": 13,
            "leftIndent": 15,
            "spaceAfter": 4
        },
        "RodapeCustom": {
            "fontSize": 8,
            "leading": 10,
            "alignment": TA_CENTER,
            "textColor": colors.grey
        }
    }
    
    for nome, props in estilos_custom.items():
        if nome not in styles:
            styles.add(ParagraphStyle(name=nome, **props))

    elementos = []

    # ======================== CAPA ========================
    elementos.append(Spacer(1, 80))
    elementos.append(Paragraph("RESULTADO DA AVALIAÇÃO – PRIVACIDADE E IA", styles["TituloMain"]))
    elementos.append(Spacer(1, 20))
    elementos.append(Paragraph(f"<b>Solução:</b> {nome_solucao}", styles["SubtituloCustom"]))
    elementos.append(Paragraph(f"<b>Sessão:</b> {session_id}", styles["SubtituloCustom"]))
    elementos.append(Paragraph(
        f"<b>Data de geração:</b> {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        styles["SubtituloCustom"]
    ))
    elementos.append(Spacer(1, 40))
    elementos.append(Paragraph("<b>TOTVS • Governança de Dados</b>", styles["SubtituloCustom"]))
    elementos.append(PageBreak())

    # ======================== PROCESSAMENTO DO CONTEÚDO ========================
    # Limpar emojis
    resultado = re.sub(r"[\u2600-\u26FF\u2700-\u27BF\U0001F000-\U0010FFFF]", "", resultado)
    
    linhas = resultado.split("\n")
    i = 0
    em_tabela = False
    linhas_tabela = []
    
    while i < len(linhas):
        linha = linhas[i].strip()
        
        # Pular linhas vazias
        if not linha:
            if not em_tabela:
                elementos.append(Spacer(1, 4))
            i += 1
            continue

        # === FONTES DA AVALIAÇÃO ===
        if "FONTES DA AVALIAÇÃO" in linha.upper():
            elementos.append(Spacer(1, 10))
            elementos.append(Paragraph("<b>FONTES DA AVALIAÇÃO:</b>", styles["SubsecaoCustom"]))
            i += 1
            continue

        # === SEPARADORES (---) ===
        if re.match(r'^-{3,}$', linha):
            elementos.append(Spacer(1, 8))
            elementos.append(HRFlowable(width="100%", thickness=1, color=colors.lightgrey))
            elementos.append(Spacer(1, 8))
            i += 1
            continue

        # === DETECÇÃO DE TABELAS ===
        if "|" in linha:
            if not em_tabela:
                em_tabela = True
                linhas_tabela = []
            linhas_tabela.append(linha)
            i += 1
            continue
        elif em_tabela:
            # Fim da tabela
            processar_tabela(linhas_tabela, elementos, styles)
            linhas_tabela = []
            em_tabela = False
            continue

        # === SEÇÕES NUMERADAS ===
        # Seção principal: "1. TÍTULO"
        if re.match(r'^\d+\.\s+[A-ZÀÁÂÃÇÉÊÍÓÔÕÚ]', linha):
            elementos.append(Spacer(1, 12))
            elementos.append(Paragraph(linha, styles["SecaoCustom"]))
            i += 1
            continue
        
        # Subseção: "1.1 Título"
        if re.match(r'^\d+\.\d+\s+[A-ZÀÁÂÃÇÉÊÍÓÔÕÚ]', linha):
            elementos.append(Spacer(1, 8))
            elementos.append(Paragraph(linha, styles["SubsecaoCustom"]))
            i += 1
            continue

        # === MARKDOWN HEADERS ===
        if linha.startswith("### "):
            elementos.append(Spacer(1, 10))
            elementos.append(Paragraph(linha[4:].strip(), styles["SecaoCustom"]))
            i += 1
            continue
        
        if linha.startswith("#### "):
            elementos.append(Spacer(1, 8))
            elementos.append(Paragraph(linha[5:].strip(), styles["SubsecaoCustom"]))
            i += 1
            continue

        # === STATUS EM DESTAQUE ===
        if linha.upper().startswith("STATUS:"):
            elementos.append(Spacer(1, 8))
            elementos.append(Paragraph(f"<b>{linha}</b>", styles["TopicoDestaque"]))
            i += 1
            continue

        # === TÓPICOS ESPECIAIS (Pontos Fortes:, Gaps Críticos:, etc) ===
        if re.match(r'^[A-ZÀÁÂÃÇÉÊÍÓÔÕÚ][^:]*(\([^)]+\))?:\s*$', linha):
            elementos.append(Spacer(1, 6))
            elementos.append(Paragraph(f"<b>{linha}</b>", styles["TopicoDestaque"]))
            i += 1
            continue

        # === LEGENDA COM CORES ===
        if linha.startswith("Legenda:") or "<b>Legenda:</b>" in linha:
            criar_legenda(linha, elementos)
            i += 1
            continue

        # === CHECKBOXES ===
        if re.match(r'^\s*•?\s*\[[\sx]\]', linha):
            checkbox = "☑" if "[x]" in linha.lower() else "☐"
            texto = re.sub(r'^\s*•?\s*\[[\sx]\]\s*', '', linha)
            elementos.append(Paragraph(f"{checkbox} {formatar_texto(texto)}", styles["TopicoItem"]))
            i += 1
            continue

        # === BULLETS ===
        if linha.startswith("• ") or linha.startswith("- "):
            texto = linha[2:].strip()
            elementos.append(Paragraph(f"• {formatar_texto(texto)}", styles["BulletCustom"]))
            i += 1
            continue

        # === ITENS NUMERADOS (dentro de listas) ===
        if re.match(r'^\d+\.\s+[^A-ZÀÁÂÃÇÉÊÍÓÔÕÚ]', linha):
            elementos.append(Paragraph(formatar_texto(linha), styles["TopicoItem"]))
            i += 1
            continue

        # === TEXTO COMUM ===
        elementos.append(Paragraph(formatar_texto(linha), styles["TextoCustom"]))
        i += 1

    # Processar última tabela se existir
    if em_tabela and linhas_tabela:
        processar_tabela(linhas_tabela, elementos, styles)

    # ======================== RODAPÉ FINAL ========================
    elementos.append(Spacer(1, 20))
    elementos.append(HRFlowable(width="100%", thickness=1, color=colors.lightgrey))
    elementos.append(Spacer(1, 10))
    elementos.append(Paragraph(
        "Gerado automaticamente pela API de Avaliação de Soluções de IA",
        styles["RodapeCustom"]
    ))
    elementos.append(Paragraph("© TOTVS – Governança de Dados", styles["RodapeCustom"]))

    doc.build(elementos)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


def formatar_texto(texto: str) -> str:
    """Converte markdown básico em tags HTML para ReportLab."""
    # Negrito **texto**
    texto = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', texto)
    # Itálico *texto*
    texto = re.sub(r'\*([^\*]+?)\*', r'<i>\1</i>', texto)
    return texto


def processar_tabela(linhas_tabela: list, elementos: list, styles):
    """Processa e adiciona uma tabela ao documento."""
    if len(linhas_tabela) < 1:
        return
    
    # Filtrar linhas de separação
    linhas_validas = []
    for linha in linhas_tabela:
        # Ignorar linhas separadoras (---, |---|---)
        if re.match(r'^[\s\-\|:]+$', linha):
            continue
        linhas_validas.append(linha)
    
    if not linhas_validas:
        return
    
    # Extrair células de cada linha
    dados_tabela = []
    max_colunas = 0
    
    for linha in linhas_validas:
        celulas = [c.strip() for c in linha.split("|")]
        # Remover primeira e última se vazias (bordas da tabela)
        if celulas and celulas[0] == "":
            celulas = celulas[1:]
        if celulas and celulas[-1] == "":
            celulas = celulas[:-1]
        
        if celulas:
            celulas_formatadas = [formatar_texto(c) for c in celulas]
            dados_tabela.append(celulas_formatadas)
            max_colunas = max(max_colunas, len(celulas_formatadas))
    
    if not dados_tabela or max_colunas == 0:
        return
    
    # Normalizar: todas as linhas com mesmo número de colunas
    for row in dados_tabela:
        while len(row) < max_colunas:
            row.append("")
    
    # Calcular larguras de colunas
    largura_disponivel = 17 * cm
    
    if max_colunas == 1:
        larguras = [largura_disponivel]
    elif max_colunas == 2:
        larguras = [8.5*cm, 8.5*cm]
    elif max_colunas == 3:
        larguras = [5.5*cm, 5.5*cm, 6*cm]
    elif max_colunas == 4:
        larguras = [5*cm, 4*cm, 4*cm, 4*cm]
    elif max_colunas == 5:
        larguras = [4*cm, 3.5*cm, 3*cm, 3.5*cm, 3*cm]
    elif max_colunas == 6:
        larguras = [3.5*cm, 3*cm, 2.5*cm, 3*cm, 2.5*cm, 2.5*cm]
    else:
        # Muitas colunas: distribuir uniformemente
        larguras = [largura_disponivel / max_colunas] * max_colunas
    
    # Criar tabela
    tabela = Table(dados_tabela, colWidths=larguras)
    
    # Estilo da tabela
    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    
    # Primeira linha como cabeçalho (fundo cinza, negrito)
    if len(dados_tabela) > 1:
        estilo.extend([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E0E0E0")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ])
    
    tabela.setStyle(TableStyle(estilo))
    
    elementos.append(Spacer(1, 8))
    elementos.append(tabela)
    elementos.append(Spacer(1, 8))


def criar_legenda(linha: str, elementos: list):
    """Cria uma legenda visual com cores."""
    legenda_texto = linha.replace("<b>Legenda:</b>", "").replace("Legenda:", "").strip()
    
    # Detectar itens da legenda
    itens = []
    if "Bloqueador" in legenda_texto:
        itens.append(("Bloqueador", colors.HexColor("#FF6B6B")))
    if "Requer mitigação" in legenda_texto or "Requer mitigaçã" in legenda_texto:
        itens.append(("Requer mitigação", colors.HexColor("#FFD93D")))
    if "Gerenciável" in legenda_texto:
        itens.append(("Gerenciável", colors.HexColor("#6BCF7F")))
    
    if not itens:
        # Fallback: texto simples
        elementos.append(Paragraph(f"<b>{linha}</b>", ParagraphStyle(name="Temp", fontSize=10)))
        return
    
    # Criar mini-tabela com cores
    dados = [["<b>Legenda:</b>"] + [f"<b>{nome}</b>" for nome, _ in itens]]
    larguras = [3*cm] + [4*cm] * len(itens)
    
    tabela = Table(dados, colWidths=larguras)
    
    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]
    
    # Aplicar cores
    for idx, (_, cor) in enumerate(itens, start=1):
        estilo.append(("BACKGROUND", (idx, 0), (idx, 0), cor))
    
    tabela.setStyle(TableStyle(estilo))
    
    elementos.append(Spacer(1, 6))
    elementos.append(tabela)
    elementos.append(Spacer(1, 8))

# ========================
# 🔧 CONFIGURAÇÕES
# ========================
_ = load_dotenv()
backend_dir = Path(__file__).parent
_ = load_dotenv(dotenv_path=backend_dir / ".env") or _
_ = load_dotenv(dotenv_path=backend_dir / ".venv" / ".env") or _


logging.basicConfig(
level=logging.INFO,
format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


USE_PROXY = os.getenv("USE_PROXY", "false").strip().lower() in {"1", "true", "yes", "on"}
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
MAX_FILE_SIZE = 10 * 1024 * 1024 # 10MB
ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt"}
TEMP_DIR = Path(tempfile.gettempdir()) / "ai_privacy_evaluations"
TEMP_DIR.mkdir(exist_ok=True)

client = None
MODEL = None

try:
    if USE_PROXY and OPENAI_API_KEY:
        from openai import OpenAI
        client = OpenAI(
            base_url="https://proxy.dta.totvs.ai",
            api_key=OPENAI_API_KEY
        )
        MODEL = "gemini-2.5-flash"
    else:
        effective_key = ANTHROPIC_API_KEY or OPENAI_API_KEY
        if effective_key:
            from anthropic import Anthropic
            client = Anthropic(api_key=effective_key)
            MODEL = "gemini-2.5-flash"
except Exception as e:
    logger.error(f"Falha ao inicializar cliente de IA: {e}.")
    client = None
    MODEL = None

def ensure_client_or_raise():
    if client is None or MODEL is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Cliente de IA não inicializado. Verifique suas variáveis de ambiente: "
                "USE_PROXY, OPENAI_API_KEY e/ou ANTHROPIC_API_KEY."
            ),
        )

# ========================
# 🤖 INICIALIZAÇÃO DO CLIENTE IA
# ========================
client = None
MODEL = None

def initialize_ai_client():
    """Inicializa o cliente de IA de forma segura"""
    global client, MODEL
    
    logger.info("=== INICIALIZANDO CLIENTE IA ===")
    logger.info(f"USE_PROXY: {USE_PROXY}")
    logger.info(f"OPENAI_API_KEY configurada: {bool(OPENAI_API_KEY)}")
    logger.info(f"OPENAI_API_KEY (primeiros 10 chars): {OPENAI_API_KEY[:10] if OPENAI_API_KEY else 'None'}...")
    
    if not OPENAI_API_KEY:
        logger.error("❌ OPENAI_API_KEY não encontrada!")
        logger.error("Verifique se existe o arquivo .env com a chave:")
        logger.error("OPENAI_API_KEY=sua_chave_aqui")
        return False
    
    try:
        if USE_PROXY:
            logger.info("🔄 Inicializando cliente via Proxy TOTVS...")
            
            # CORREÇÃO 1: Importar openai corretamente
            try:
                logger.info("📦 Importando biblioteca openai...")
                import openai
                logger.info(f"✅ Biblioteca OpenAI importada com sucesso. Versão: {getattr(openai, '__version__', 'desconhecida')}")
            except ImportError as import_error:
                logger.error("❌ Biblioteca 'openai' não encontrada!")
                logger.error("Execute: pip install openai")
                logger.error(f"Erro de importação: {import_error}")
                return False
            
            # CORREÇÃO 2: Configurar cliente com headers corretos se necessário
            try:
                logger.info("🔧 Criando cliente OpenAI...")
                client = openai.OpenAI(
                    base_url="https://proxy.dta.totvs.ai",
                    api_key=OPENAI_API_KEY,
                    # Adicionar timeout para evitar travamentos
                    timeout=60.0
                )
                logger.info("✅ Cliente OpenAI criado com sucesso!")
                
                # CORREÇÃO 3: Verificar modelo disponível na proxy TOTVS
                MODEL = "gemini-2.5-flash"  # Modelo mais recente
                logger.info(f"🎯 Modelo definido: {MODEL}")
                logger.info(f"🌐 Base URL: https://proxy.dta.totvs.ai")
                
                # CORREÇÃO 4: Teste de conectividade mais robusto
                try:
                    logger.info("🧪 Testando conectividade com o modelo...")
                    test_response = client.chat.completions.create(
                        model=MODEL,
                        messages=[{"role": "user", "content": "Teste de conectividade. Responda apenas 'OK'."}],
                        max_tokens=10,
                        temperature=0.1,
                    )
                    response_text = test_response.choices[0].message.content.strip()
                    logger.info(f"✅ Teste de conectividade bem-sucedido: {response_text}")
                    logger.info("✅ Cliente IA totalmente inicializado!")
                    return True
                    
                except Exception as test_error:
                    logger.error(f"❌ Teste de conectividade falhou: {test_error}")
                    logger.error(f"Tipo do erro: {type(test_error).__name__}")
                    logger.error("Possíveis causas:")
                    logger.error("1. API Key inválida ou expirada")
                    logger.error("2. Proxy TOTVS indisponível")
                    logger.error("3. Modelo não suportado pela proxy")
                    logger.error("4. Problemas de rede/firewall")
                    
                    # Tentar modelos alternativos
                    alternative_models = ["gemini-2.5-flash-lite", "gemini-2.5-flash", "claude-3-sonnet", "claude-3-7-sonnet", "gpt-4", "gpt-3.5-turbo"]
                    for alt_model in alternative_models:
                        try:
                            logger.info(f"🔄 Testando modelo alternativo: {alt_model}")
                            test_response = client.chat.completions.create(
                                model=alt_model,
                                messages=[{"role": "user", "content": "OK"}],
                                max_tokens=5,
                                temperature=0.1,
                            )
                            MODEL = alt_model
                            logger.info(f"✅ Modelo alternativo {alt_model} funcionando!")
                            return True
                        except Exception as alt_error:
                            logger.warning(f"⚠️ Modelo {alt_model} também falhou: {alt_error}")
                            continue
                    
                    logger.error("❌ Todos os modelos testados falharam")
                    return False
                
            except Exception as client_error:
                logger.error(f"❌ Erro ao criar cliente OpenAI: {client_error}")
                logger.error(f"Tipo do erro: {type(client_error).__name__}")
                return False
            
        else:
            logger.info("🔄 Inicializando cliente Anthropic direto...")
            try:
                logger.info("📦 Importando biblioteca anthropic...")
                from anthropic import Anthropic
                logger.info("✅ Biblioteca Anthropic importada!")
                
                client = Anthropic(api_key=OPENAI_API_KEY)
                MODEL = "gemini-2.5-flash"
                
                logger.info(f"✅ Cliente Anthropic inicializado!")
                logger.info(f"🎯 Modelo: {MODEL}")
                return True
                
            except ImportError:
                logger.error("❌ Biblioteca 'anthropic' não instalada. Execute: pip install anthropic")
                return False
                
    except Exception as e:
        logger.error(f"❌ Falha ao inicializar cliente de IA: {e}")
        logger.error(f"Tipo do erro: {type(e).__name__}")
        logger.error(f"Detalhes: {str(e)}")
        return False

# ========================
# 🚀 INICIALIZAÇÃO DA API
# ========================
app = FastAPI(
    title="API de Avaliação de Soluções de IA",
    description="Sistema de avaliação de privacidade e segurança para soluções de IA",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000", 
        "http://127.0.0.1:3000", 
        "http://localhost:5173", 
        "http://127.0.0.1:5173",
        "http://localhost:8080",
        "http://127.0.0.1:8080"
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# ========================
# 📋 MODELOS PYDANTIC
# ========================
class AvaliacaoRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    nome_solucao: str = Field(..., min_length=1, max_length=200)
    fontes: List[str] = Field(..., min_items=1)

    @validator('fontes')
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

# ========================
# 💾 ARMAZENAMENTO EM MEMÓRIA
# ========================
historico_conversas: Dict[str, List[Dict[str, str]]] = {}
sessions_data: Dict[str, Dict] = {}

# ========================
# 🔧 FUNÇÕES AUXILIARES
# ========================
def ensure_client_or_raise():
    """Verifica se o cliente IA está disponível"""
    if client is None or MODEL is None:
        logger.error("Cliente IA não está inicializado!")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, 
            detail="Serviço de IA indisponível. Verifique a configuração da API Key."
        )

def save_session_data(session_id: str, data: Dict):
    """Salva dados da sessão"""
    sessions_data[session_id] = {
        **sessions_data.get(session_id, {}), 
        **data, 
        "last_updated": datetime.now()
    }

def validate_session(session_id: str) -> bool:
    """Valida se a sessão existe"""
    return session_id in historico_conversas

def gerar_prompt_avaliacao(nome_solucao: str, fontes: List[str]) -> str:
    """Gera o prompt para avaliação de privacidade"""
    fontes_numeradas = "\n".join([f"{i+1}. {fonte}" for i, fonte in enumerate(fontes)])
    
    return f"""
Você é um especialista sênior em privacidade de dados, segurança da informação e conformidade regulatória, 
com foco em avaliação de soluções de IA sob a perspectiva de Privacy by Design e frameworks NIST.

Sua tarefa é realizar uma análise técnica detalhada da solução de IA **{nome_solucao}** baseada nas fontes fornecidas.

Você deve responder exatamente no formato Markdown abaixo, preenchendo todas as seções. 
Se não houver informações nas fontes, escreva "Não encontrado nas fontes".
Não omita nenhuma seção, mesmo se estiver vazia.

### 📋 FONTES DA AVALIAÇÃO:
{fontes_numeradas}

---

### 1. 📝 PERFIL DA SOLUÇÃO

#### 1.1 Identificação
- **Nome da Solução:** {nome_solucao}
- **Fornecedor/Desenvolvedor:** [Identifique a partir das fontes]
- **Categoria:** [Ex: Chatbot, Analytics, Reconhecimento facial]
- **Modelo de Distribuição:** [SaaS, On-premise, Híbrido]

#### 1.2 Caracterização do Tratamento
- **Finalidade Principal:** [Descreva o propósito e casos de uso]
- **Tipos de Dados Processados:** 
  - Pessoais: [Liste]
  - Sensíveis (Art. 5º, II LGPD): [Liste]
  - Biométricos: [Se aplicável]
  - Comportamentais: [Padrões, históricos]
- **Base Legal:** [Consentimento, Legítimo interesse, Execução contratual, etc.]
- **Volumetria Estimada:** [Quantidade de dados/usuários]

#### 1.3 Infraestrutura e Cadeia de Processamento
- **Localização do Processamento:** [País/Região]
- **Localização do Armazenamento:** [Datacenter/Cloud]
- **Transferência Internacional:** [Sim/Não - Países destino]
- **Mecanismos de Salvaguarda:** [SCC, Adequação, Consentimento]
- **Subprocessadores:** 
  | Nome | Função | Localização | Dados Acessados |
  |------|--------|-------------|-----------------|
  | [Subproc. 1] | [Função] | [País] | [Tipo de dados] |

---

### 2. 🔒 ANÁLISE PRIVACY BY DESIGN

Avalie cada princípio com score ⚫ (Alto) / 🟡 (Médio) / 🔴 (Baixo):

| Princípio | Score | Implementação Identificada | Gaps |
|-----------|-------|---------------------------|------|
| **Minimização de Dados** | ⚫/🟡/🔴 | [Como limita coleta ao necessário] | [O que falta] |
| **Finalidade e Proporcionalidade** | ⚫/🟡/🔴 | [Alinhamento coleta x finalidade] | [Desvios] |
| **Retenção e Descarte** | ⚫/🟡/🔴 | [Políticas e automação] | [Ausências] |
| **Pseudonimização/Anonimização** | ⚫/🟡/🔴 | [Técnicas implementadas] | [Fraquezas] |
| **Criptografia** | ⚫/🟡/🔴 | [Em trânsito/repouso, algoritmos] | [Vulnerabilidades] |
| **Transparência e Consentimento** | ⚫/🟡/🔴 | [Clareza, granularidade, revogação] | [Opacidades] |
| **Controle do Usuário** | ⚫/🟡/🔴 | [Direitos LGPD implementados] | [Direitos ausentes] |
| **Explicabilidade da IA** | ⚫/🟡/🔴 | [Interpretabilidade do modelo] | [Black boxes] |
| **Auditoria e Logs** | ⚫/🟡/🔴 | [Eventos registrados, retenção] | [Gaps de rastreabilidade] |

**Score Consolidado Privacy by Design:** [X/100]

---

### 3. 📊 NIST PRIVACY FRAMEWORK

| Função | Subcategoria | Aderência | Justificativa |
|--------|--------------|-----------|---------------|
| **IDENTIFY** | ID.IM-P3 - Categorização de dados | ⚫/🟡/🔴 | [Evidências/Gaps] |
| | ID.RA-P4 - Avaliação de riscos | ⚫/🟡/🔴 | [DPIA realizada?] |
| **GOVERN** | GV.PO-P1 - Política de privacidade | ⚫/🟡/🔴 | [Existência/Adequação] |
| | GV.AT-P2 - Papéis e responsabilidades | ⚫/🟡/🔴 | [Definição clara?] |
| **CONTROL** | CT.DM-P2 - Minimização de dados | ⚫/🟡/🔴 | [Coleta mínima?] |
| | CT.DP-P3 - Criptografia | ⚫/🟡/🔴 | [Protocolos/Algoritmos] |
| | CT.DM-P4 - Retenção de dados | ⚫/🟡/🔴 | [Prazos definidos?] |
| **COMMUNICATE** | CM.AW-P2 - Consentimento | ⚫/🟡/🔴 | [Granular/Informado?] |
| | CM.AW-P3 - Conscientização | ⚫/🟡/🔴 | [Treinamento equipe?] |
| **PROTECT** | PR.DS-P1 - Dados em repouso | ⚫/🟡/🔴 | [AES-256?] |
| | PR.DS-P2 - Dados em trânsito | ⚫/🟡/🔴 | [TLS 1.3?] |
| | PR.AC-P1 - Identidade e acesso | ⚫/🟡/🔴 | [MFA/RBAC?] |

**Score Consolidado NIST Privacy:** [X/100]

---

### 4. 🤖 NIST AI RISK MANAGEMENT FRAMEWORK

| Função | Avaliação | Score |
|--------|-----------|-------|
| **GOVERN** | [Estruturas de governança de IA: políticas, comitês de ética, responsabilidades] | ⚫/🟡/🔴 |
| **MAP** | [Identificação de riscos: bias, discriminação, opacidade, vazamento de dados] | ⚫/🟡/🔴 |
| **MEASURE** | [Métricas implementadas: accuracy por grupo, fairness, taxa de reidentificação] | ⚫/🟡/🔴 |
| **MANAGE** | [Controles: testes de bias, red teaming, monitoramento de drift, kill switch] | ⚫/🟡/🔴 |

**Riscos Específicos de IA Identificados:**
- **Bias Algorítmico:** [Probabilidade/Impacto] - [Controles atuais]
- **Falta de Explicabilidade:** [Probabilidade/Impacto] - [Controles atuais]
- **Model Drift:** [Probabilidade/Impacto] - [Controles atuais]
- **Ataques Adversariais:** [Probabilidade/Impacto] - [Controles atuais]

**Score Consolidado AI RMF:** [X/100]

---

### 5. ⚠️ MATRIZ DE RISCOS CRÍTICOS

| ID | Risco | Criticidade | Prob. | Impacto | Controles Atuais | Risco Residual | Recomendações |
|----|-------|-------------|-------|---------|------------------|----------------|---------------|
| R1 | [Ex: Transferência internacional sem SCC] | 🔴 Alta | Alta | Alto | [Nenhum] | 🔴 Crítico | [Implementar SCC imediatamente] |
| R2 | [Ex: Ausência de DPIA - Art. 38 LGPD] | 🔴 Alta | Alta | Alto | [Nenhum] | 🔴 Crítico | [Realizar DPIA antes da implementação] |
| R3 | [Ex: Viés discriminatório não testado] | 🟡 Média | Alta | Médio | [Parcial] | 🟡 Alto | [Auditorias trimestrais de fairness] |
| R4 | [Ex: Logs retidos por apenas 90 dias] | 🟢 Baixa | Baixa | Médio | [Adequado] | 🟢 Baixo | [Estender para 12 meses] |

**Legenda:** 🔴 Bloqueador | 🟡 Requer mitigação | 🟢 Gerenciável

---

### 6. 📄 RECOMENDAÇÕES CONTRATUAIS ESSENCIAIS

#### 6.1 Cláusulas Obrigatórias
- **Definição de Papéis:** Controlador/Operador conforme Art. 5º LGPD
- **Auditoria:** Direito de auditoria [frequência] com acesso a logs e documentação
- **Incidentes:** Notificação em até [24-48h] com relatório completo em [X dias]
- **Subprocessamento:** Autorização prévia escrita para novos subprocessadores
- **Transferência Internacional:** SCC obrigatórias se dados saírem do Brasil
- **Retenção de Dados:** Prazos claros e eliminação certificada ao fim do contrato
- **Responsabilidade:** Solidária conforme Art. 42 LGPD com seguros adequados

#### 6.2 SLAs de Privacidade
| Métrica | Target | Penalidade |
|---------|--------|------------|
| Resposta a solicitação de titular | < 5 dias | [Crédito X%] |
| Notificação de incidente (T0) | < 24h | [Multa R$ X] |
| Disponibilidade | 99.9% | [Crédito progressivo] |

---

### 7. ✅ CONCLUSÃO E DECISÃO

#### 7.1 Scores Consolidados
- **Privacy by Design:** [X/100]
- **NIST Privacy Framework:** [X/100]
- **NIST AI RMF:** [X/100]
- **SCORE GERAL:** [X/100]

#### 7.2 Síntese de Conformidade
**Pontos Fortes:**
1. [Ponto forte 1 específico]
2. [Ponto forte 2 específico]
3. [Ponto forte 3 específico]

**Gaps Críticos (Bloqueadores):**
1. [Gap crítico 1] - Violação: Art. X LGPD
2. [Gap crítico 2] - Violação: Art. Y LGPD

**Gaps Significativos (Alta Prioridade):**
1. [Gap significativo 1]
2. [Gap significativo 2]

#### 7.3 Decisão Final

**STATUS:** [Selecione uma opção]

☐ **APROVADA SEM RESSALVAS**
- Score ≥ 85/100
- Sem gaps críticos
- Implementação autorizada imediatamente
- Validade: [12 meses]

☐ **APROVADA COM RESSALVAS**
- Score 70-84/100
- Gaps não críticos identificados
- **Condições obrigatórias:**
  1. [Condição específica 1] - Prazo: [data]
  2. [Condição específica 2] - Prazo: [data]
- Implementação piloto autorizada
- Reavaliação obrigatória em: [data]

☐ **REPROVADA - REQUER CORREÇÕES**
- Score 40-69/100
- Gaps críticos bloqueadores identificados
- **Ações obrigatórias antes de nova avaliação:**
  1. [Ação obrigatória 1]
  2. [Ação obrigatória 2]
- Nova avaliação após correções

☐ **REPROVADA - NÃO RECOMENDADA**
- Score < 40/100
- Riscos inaceitáveis
- Não conformidade grave com LGPD
- Recomendação: Buscar solução alternativa

#### 7.4 Justificativa da Decisão

[Elabore 2-3 parágrafos fundamentando a decisão, incluindo:]
- **Técnico:** Principais controles implementados ou ausentes
- **Legal:** Artigos LGPD atendidos/violados e consequências regulatórias
- **Risco:** Análise de riscos residuais vs apetite organizacional
- **Contexto:** Criticidade para o negócio, alternativas disponíveis

**Exemplo:**
"A solução apresenta controles robustos de criptografia e consentimento, atingindo 76/100 no score geral. 
Entretanto, identificou-se ausência de DPIA (Art. 38 LGPD) para tratamento de dados sensíveis de saúde 
e transferência internacional sem SCC (Art. 33 LGPD), configurando gaps críticos. A decisão de APROVAÇÃO 
COM RESSALVAS fundamenta-se na criticidade operacional da solução e compromisso contratual do fornecedor 
em sanar gaps em 60 dias, com implementação inicial restrita a piloto com 100 usuários e processamento 
exclusivo em território nacional até adequação completa."

#### 7.5 Próximos Passos

**Imediato (0-7 dias):**
- [ ] Comunicar decisão às partes interessadas
- [ ] Formalizar condições em adendo contratual
- [ ] [Outra ação crítica]

**Curto Prazo (30 dias):**
- [ ] Validar cumprimento da condição 1
- [ ] Estabelecer KPIs de monitoramento
- [ ] [Outra ação prioritária]

**Reavaliação:** [Data específica] - Validar cumprimento de todas as condições

---

**Elaborado por:** [Nome/Cargo] | **Data:** [Data] | **Validade:** [12 meses ou até gatilho]
"""

def cleanup_old_sessions():
    """Remove sessões antigas (mais de 24h)"""
    cutoff_time = datetime.now() - timedelta(hours=24)
    sessions_to_remove = []
    
    for session_id, data in list(sessions_data.items()):
        if data.get("last_updated", datetime.now()) < cutoff_time:
            sessions_to_remove.append(session_id)
    
    for session_id in sessions_to_remove:
        historico_conversas.pop(session_id, None)
        sessions_data.pop(session_id, None)
        logger.info(f"Sessão {session_id} removida por inatividade")

def generate_pdf_content(session_id: str, resultado: str) -> bytes:
    """Gera conteúdo PDF da avaliação"""
    try:
        content = f"""
RELATÓRIO DE AVALIAÇÃO DE PRIVACIDADE
=====================================

Sessão: {session_id}
Data: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}

{resultado}

=====================================
Gerado pela API de Avaliação de IA
"""
        return content.encode('utf-8')
    except Exception as e:
        logger.error(f"Erro ao gerar PDF: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erro ao gerar PDF"
        )

def _add_toc(paragraph):
    """Insere um campo TOC (Table of Contents). O Word renderiza ao atualizar campos."""
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), 'TOC \\o "1-3" \\h \\z \\u')
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "Tabela de Conteúdos (atualize os campos para exibir)"
    r.append(t)
    fld.append(r)
    paragraph._p.append(fld)


def gerar_relatorio_docx(session_id: str, nome_solucao: str, resultado: str, cover_image_path: Optional[str] = None) -> bytes:
    resultado = re.sub(r"[\U00010000-\U0010ffff]", "", resultado)
    """
    Gera o relatório .docx de avaliação com base no resultado da IA.
    Retorna os bytes do arquivo.
    """
    doc = Document()

    # Margens e fonte base
    for section in doc.sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)

    normal = doc.styles["Normal"].font
    normal.name = "Calibri"
    normal.size = Pt(11)

    # CAPA
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Resultado da Avaliação\n")
    r.bold = True
    r.font.size = Pt(28)

    p2 = doc.add_paragraph(f"{nome_solucao} • Avaliação de Privacidade e IA\n")
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.runs[0].font.size = Pt(14)

    if cover_image_path and os.path.exists(cover_image_path):
        pic = doc.add_picture(cover_image_path, width=Inches(5.5))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_page_break()

    # SUMÁRIO (TOC)
    doc.add_paragraph("Sumário", style="Heading 1")
    _add_toc(doc.add_paragraph())
    doc.add_page_break()

    # Helpers
    def h1(text): doc.add_paragraph(text, style="Heading 1")
    def h2(text): doc.add_paragraph(text, style="Heading 2")
    def bullet(text): doc.add_paragraph(text, style="List Bullet")
    def kv(label, value):
        p = doc.add_paragraph()
        r1 = p.add_run(f"{label}: ")
        r1.bold = True
        p.add_run(value)

    # Corpo principal do resultado
    h1("Resultado da Avaliação")
    for bloco in resultado.split("\n\n"):
        bloco = bloco.strip()
        if not bloco:
            continue
        if bloco.startswith("### "):
            h1(bloco.replace("###", "").strip())
        elif bloco.startswith("#### "):
            h2(bloco.replace("####", "").strip())
        elif bloco.startswith("- "):
            bullet(bloco.replace("- ", "").strip())
        else:
            doc.add_paragraph(bloco)

    doc.add_page_break()

    # Rodapé
    doc.add_paragraph(f"Relatório gerado automaticamente pela API de Avaliação de IA", style="Normal")
    doc.add_paragraph(f"Sessão: {session_id}", style="Normal")
    doc.add_paragraph(f"© TOTVS – Governança de Dados", style="Normal")

    # Retornar como bytes
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()

# ========================
# 🏥 HEALTH CHECKS
# ========================
@app.get("/", response_model=HealthResponse)
def health_check():
    """Health check básico"""
    return HealthResponse(
        status="healthy",
        api_key_configured=bool(OPENAI_API_KEY),
        ai_client_initialized=bool(client and MODEL),
        model_name=MODEL
    )

@app.get("/health", response_model=HealthResponse)
def detailed_health():
    """Health check detalhado"""
    return HealthResponse(
        status="healthy" if (client and MODEL) else "degraded",
        api_key_configured=bool(OPENAI_API_KEY),
        ai_client_initialized=bool(client and MODEL),
        model_name=MODEL
    )

@app.get("/debug/config")
def debug_config():
    """Debug das configurações (apenas para desenvolvimento)"""
    return {
        "USE_PROXY": USE_PROXY,
        "api_key_configured": bool(OPENAI_API_KEY),
        "api_key_preview": OPENAI_API_KEY[:10] + "..." if OPENAI_API_KEY else None,
        "client_initialized": bool(client),
        "model_name": MODEL,
        "temp_dir": str(TEMP_DIR),
        "temp_dir_exists": TEMP_DIR.exists(),
        "python_path": str(Path(__file__).parent),
        "env_files_checked": [
            str(Path(__file__).parent / ".env"),
            str(Path(__file__).parent.parent / ".env"),
            ".env"
        ]
    }

# ========================
# 📊 ENDPOINTS DE STATUS
# ========================
@app.get("/status/sessions")
def get_sessions_status():
    """Status das sessões ativas"""
    return jsonable_encoder({
        "total_sessions": len(sessions_data),
        "active_conversations": len(historico_conversas),
        "ai_client_status": "initialized" if client else "not_initialized",
        "model_name": MODEL,
        "timestamp": datetime.now()
    })

# ========================
# 🔍 ENDPOINT PRINCIPAL DE AVALIAÇÃO
# ========================
@app.post("/avaliar_privacidade", response_model=AvaliacaoResponse)
async def avaliar_privacidade(request: AvaliacaoRequest, background_tasks: BackgroundTasks):
    """Realiza avaliação de privacidade e segurança de uma solução de IA"""
    try:
        # Verificar se o cliente está disponível
        ensure_client_or_raise()
        
        logger.info(f"🚀 Iniciando avaliação para sessão: {request.session_id}")
        logger.info(f"📝 Solução: {request.nome_solucao}")
        logger.info(f"📚 Fontes: {len(request.fontes)}")
        
        # Limpeza em background
        background_tasks.add_task(cleanup_old_sessions)
        
        # Gerar prompt
        prompt = gerar_prompt_avaliacao(request.nome_solucao, request.fontes)
        
        # Inicializar histórico
        historico = historico_conversas.setdefault(request.session_id, [])
        historico.append({"role": "user", "content": prompt})
        
        # Salvar dados da sessão
        save_session_data(request.session_id, {
            "nome_solucao": request.nome_solucao,
            "fontes": request.fontes,
            "created_at": datetime.now()
        })
        
        # Fazer requisição para IA
        tokens_used = None
        resultado = ""
        
        try:
            logger.info(f"🤖 Enviando requisição para {MODEL}...")
            
            if USE_PROXY:
                response = client.chat.completions.create(
                    model=MODEL,
                    messages=[
                        {"role": "system", "content": "Você é um especialista em privacidade e segurança de dados com ampla experiência em LGPD, GDPR, NIST Privacy Framework e NIST AI Risk Management Framework."}
                    ] + historico,
                    max_tokens=10000,
                    temperature=0.2,
                )
                resultado = response.choices[0].message.content
                tokens_used = getattr(response, 'usage', None) and getattr(response.usage, 'total_tokens', None)
                
                logger.info(f"✅ Resposta recebida. Tokens utilizados: {tokens_used}")
                
            else:
                response = client.messages.create(
                    model=MODEL,
                    max_tokens=10000,
                    temperature=0.2,
                    messages=historico,
                )
                if hasattr(response, 'content') and isinstance(response.content, (list, tuple)):
                    resultado = response.content[0].text
                else:
                    resultado = getattr(response, 'text', str(response))
                
                logger.info(f"✅ Resposta recebida do Anthropic")
                
        except Exception as e:
            logger.error(f"❌ Erro na chamada ao cliente IA: {e}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, 
                detail=f"Erro no serviço de IA: {str(e)}"
            )
        
        # Salvar resposta no histórico
        historico.append({"role": "assistant", "content": resultado})
        
        # Atualizar dados da sessão
        save_session_data(request.session_id, {
            "resultado": resultado,
            "completed_at": datetime.now()
        })
        
        logger.info(f"✅ Avaliação concluída para sessão: {request.session_id}")
        
        return AvaliacaoResponse(
            resultado=resultado,
            session_id=request.session_id,
            timestamp=datetime.now(),
            tokens_utilizados=tokens_used
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro na avaliação {request.session_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro interno: {str(e)}"
        )

# ========================
# 💬 ENDPOINT DE CHAT
# ========================
@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Chat contextual sobre a avaliação realizada, usando agente RAG/chatbot com fontes/textos da sessão"""
    try:
        ensure_client_or_raise()

        if not validate_session(request.session_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sessão não encontrada. Realize uma avaliação primeiro."
            )

        logger.info(f"💬 Chat iniciado para sessão: {request.session_id}")

        historico = historico_conversas.get(request.session_id, [])
        historico.append({"role": "user", "content": request.pergunta})

        # Buscar fontes/textos da sessão
        session_data = sessions_data.get(request.session_id, {})
        fontes = session_data.get("fontes", [])
        texto_extraido = session_data.get("texto_extraido_preview")
        resultado = session_data.get("resultado")

        # Importar criar_chatbot
        try:
            from rag_chatbot import criar_chatbot, responder_qa_chain
        except ImportError:
            def criar_chatbot(fontes=None, textos_arquivos=None):
                raise HTTPException(status_code=500, detail="Função criar_chatbot não implementada.")
            def responder_qa_chain(qa_chain, pergunta):
                raise HTTPException(status_code=500, detail="Função responder_qa_chain não implementada.")
        # Instanciar chatbot com pelo menos um dos insumos
        fontes_list = fontes if fontes else []
        textos_list = [texto_extraido] if texto_extraido else []
        if not fontes_list and not textos_list:
            # fallback: tentar usar resultado da avaliação se existir
            if resultado:
                fontes_list = [resultado]
            else:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Não há fontes, arquivos ou resultado disponíveis para responder a pergunta."
                )
        chatbot = criar_chatbot(fontes=fontes_list, textos_arquivos=textos_list)

        # Obter resposta do chatbot
        try:
            resultado = responder_qa_chain(chatbot, request.pergunta)
            resposta = resultado["resposta"]
            fontes = resultado["fontes"]
        except Exception as e:
            logger.error(f"❌ Erro no agente RAG/chatbot: {e}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Erro no agente RAG/chatbot: {str(e)}"
            )

        # Salvar resposta no histórico
        historico.append({"role": "assistant", "content": resposta})
        if len(historico) > 40:
            historico_conversas[request.session_id] = historico[-40:]

        logger.info(f"✅ Chat concluído para sessão: {request.session_id}")

        return ChatResponse(
            resposta=resposta,
            session_id=request.session_id,
            timestamp=datetime.now(),
            historico_resumido=historico[-10:]
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro no chat {request.session_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro no processamento do chat: {str(e)}"
        )

# ========================
# 📄 DOWNLOAD RELATÓRIO
# ========================
@app.get("/download_relatorio")
async def download_relatorio(session_id: str):
    """Gera e baixa o relatório em PDF (sem Pandoc/LaTeX)."""
    try:
        if not validate_session(session_id):
            raise HTTPException(status_code=404, detail="Sessão não encontrada")

        session_data = sessions_data.get(session_id, {})
        resultado = session_data.get("resultado")
        nome_solucao = session_data.get("nome_solucao", "Solução de IA")

        if not resultado:
            raise HTTPException(status_code=404, detail="Avaliação não encontrada para esta sessão")

        logo_path = os.path.join(os.path.dirname(__file__), "logo_totvs.png")
        pdf_bytes = gerar_relatorio_pdf_formatado(session_id, nome_solucao, resultado)

        pdf_path = TEMP_DIR / f"avaliacao_{session_id}.pdf"
        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)

        logger.info(f"📄 PDF gerado diretamente para sessão: {session_id}")
        return FileResponse(
            path=pdf_path,
            filename=f"avaliacao_privacidade_{session_id[:8]}.pdf",
            media_type="application/pdf"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro ao gerar relatório PDF: {e}")
        raise HTTPException(status_code=500, detail=f"Erro ao gerar PDF: {str(e)}")

# ========================
# 📁 UPLOAD DE ARQUIVOS
# ========================
@app.post("/upload_and_analyze/{session_id}")
async def upload_and_analyze(session_id: str, file: UploadFile = File(...)):
    """
    Faz upload de um arquivo, extrai seu texto e executa uma análise automatizada
    de privacidade e proteção de dados usando o agente RAG.
    """
    try:
        if not file:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Nenhum arquivo enviado."
            )

        logger.info(f"📂 Iniciando upload e análise automática para sessão {session_id}")
        file_ext = Path(file.filename).suffix.lower()
        # ✅ Validação de extensão e tamanho
        if file_ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Tipo de arquivo {file_ext} não permitido."
            )
        content = await file.read()
        size = len(content)
        if size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Arquivo {file.filename} excede o tamanho máximo de 10MB."
            )
        # ✅ Salvar temporariamente
        file_path = TEMP_DIR / f"{session_id}_{uuid.uuid4()}{file_ext}"
        with open(file_path, "wb") as f:
            f.write(content)
        logger.info(f"💾 Arquivo salvo temporariamente em {file_path}")
        # ✅ Extração de texto (função do rag_chatbot.py)
        try:
            from backend.rag_chatbot import extrair_texto_arquivo
        except ImportError:
            try:
                from rag_chatbot import extrair_texto_arquivo
            except ImportError:
                extrair_texto_arquivo = None
        if extrair_texto_arquivo is None:
            raise HTTPException(status_code=500, detail="Função de extração de texto não disponível.")
        class DummyFile:
            def __init__(self, path, filename, content_type):
                self.file = open(path, "rb")
                self.name = filename
                self.content_type = content_type
            def read(self):
                self.file.seek(0)
                return self.file.read()
            def close(self):
                self.file.close()
        fake_file = DummyFile(file_path, file.filename, file.content_type)
        try:
            texto_extraido = extrair_texto_arquivo(fake_file)
        finally:
            fake_file.close()
        if not texto_extraido or not texto_extraido.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Não foi possível extrair texto legível do arquivo enviado."
            )
        logger.info(f"📑 Texto extraído com {len(texto_extraido)} caracteres.")
        # ✅ Criação do agente RAG e análise automática
        try:
            from backend.rag_chatbot import criar_chatbot
        except ImportError:
            try:
                from rag_chatbot import criar_chatbot
            except ImportError:
                criar_chatbot = None
        if criar_chatbot is None:
            raise HTTPException(status_code=500, detail="Função de criação do chatbot não disponível.")
        chatbot = criar_chatbot(fontes=[], textos_arquivos=[texto_extraido])
        pergunta_inicial = (
            "Com base no documento enviado, identifique: "
            "quem é o Encarregado de Dados (DPO), "
            "quais políticas de privacidade são descritas, "
            "e quem é o responsável técnico pelos dados."
        )
        logger.info("🤖 Enviando documento para análise RAG...")
        resposta = chatbot.run(pergunta_inicial)
        logger.info("✅ Análise concluída com sucesso.")
        # ✅ Salvar sessão e metadados
        save_session_data(session_id, {
            "uploaded_file": file.filename,
            "path": str(file_path),
            "texto_extraido_preview": texto_extraido[:1000],
            "resposta_agente": resposta,
            "last_updated": datetime.now()
        })
        return JSONResponse(content={
            "session_id": session_id,
            "arquivo": file.filename,
            "tamanho_bytes": size,
            "resumo": resposta[:800],
            "mensagem": "Upload e análise concluídos com sucesso."
        })
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro em upload_and_analyze: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro no processamento do arquivo: {str(e)}"
        )

# ========================
# 🗑️ LIMPEZA DE SESSÃO
# ========================
@app.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """Remove uma sessão específica"""
    try:
        if session_id not in sessions_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sessão não encontrada"
            )
        
        # Remove dados da memória
        historico_conversas.pop(session_id, None)
        session_data = sessions_data.pop(session_id, {})
        
        # Remove arquivos temporários se existirem
        uploaded_files = session_data.get("uploaded_files", [])
        for file_info in uploaded_files:
            try:
                file_path = Path(file_info.get("path", ""))
                if file_path.exists():
                    file_path.unlink()
                    logger.info(f"🗑️ Arquivo removido: {file_path}")
            except Exception as cleanup_error:
                logger.warning(f"⚠️ Erro ao remover arquivo: {cleanup_error}")
        
        logger.info(f"🗑️ Sessão {session_id} removida com sucesso")
        
        return jsonable_encoder({
            "message": "Sessão removida com sucesso",
            "session_id": session_id,
            "files_removed": len(uploaded_files)
        })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro ao remover sessão {session_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erro ao remover sessão"
        )

# ========================
# 🔄 REINICIALIZAÇÃO DO CLIENTE IA
# ========================
@app.post("/reinitialize_ai")
async def reinitialize_ai_client():
    """Endpoint para forçar reinicialização do cliente IA"""
    global client, MODEL
    
    logger.info("🔄 Forçando reinicialização do cliente IA...")
    
    # Reset das variáveis globais
    client = None
    MODEL = None
    
    # Reinicializar
    success = initialize_ai_client()
    
    status_msg = "Cliente IA reinicializado com sucesso" if success else "Falha na reinicialização do cliente IA"
    logger.info(f"{'✅' if success else '❌'} {status_msg}")
    
    return jsonable_encoder({
        "success": success,
        "message": status_msg,
        "client_initialized": bool(client),
        "model_name": MODEL,
        "timestamp": datetime.now()
    })

# ========================
# 🔧 ENDPOINT DE TESTE DE CONEXÃO
# ========================
@app.post("/test_ai_connection")
async def test_ai_connection():
    """Testa a conexão com o serviço de IA"""
    try:
        ensure_client_or_raise()
        
        logger.info("🧪 Testando conexão com o serviço de IA...")
        
        test_messages = [{"role": "user", "content": "Teste de conectividade. Responda apenas 'Conexão OK'."}]
        
        if USE_PROXY:
            response = client.chat.completions.create(
                model=MODEL,
                messages=test_messages,
                max_tokens=50,
                temperature=0.1,
            )
            result = response.choices[0].message.content.strip()
            tokens_used = getattr(response.usage, 'total_tokens', None) if hasattr(response, 'usage') else None
        else:
            response = client.messages.create(
                model=MODEL,
                max_tokens=50,
                temperature=0.1,
                messages=test_messages,
            )
            if hasattr(response, 'content') and isinstance(response.content, (list, tuple)):
                result = response.content[0].text
            else:
                result = getattr(response, 'text', str(response))
            tokens_used = None
        
        logger.info(f"✅ Teste de conexão bem-sucedido: {result}")
        
        return jsonable_encoder({
            "success": True,
            "message": "Conexão com IA estabelecida com sucesso",
            "response": result,
            "model_used": MODEL,
            "tokens_used": tokens_used,
            "timestamp": datetime.now()
        })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erro no teste de conexão: {e}")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=jsonable_encoder({
                "success": False,
                "message": f"Falha no teste de conexão: {str(e)}",
                "error_type": type(e).__name__,
                "timestamp": datetime.now()
            })
        )

# ========================
# 🚀 INICIALIZAR CLIENTE AQUI (ANTES DOS EVENTOS)
# ========================
# Inicializar cliente na importação do módulo
ai_initialized = initialize_ai_client()

if not ai_initialized:
    logger.error("🚨 ATENÇÃO: Cliente de IA não foi inicializado!")
    logger.error("A API será iniciada, mas os endpoints de avaliação não funcionarão.")
    logger.error("💡 Verifique:")
    logger.error("1. Se o arquivo .env existe e contém OPENAI_API_KEY")
    logger.error("2. Se a biblioteca 'openai' está instalada: pip install openai")
    logger.error("3. Se a API Key é válida")
    logger.error("4. Se o proxy TOTVS está disponível")
else:
    logger.info("✅ Cliente de IA inicializado com sucesso!")

# ========================
# 🚀 STARTUP EVENT
# ========================
@app.on_event("startup")
async def startup_event():
    """Evento executado no startup da aplicação"""
    logger.info("🚀 API de Avaliação de IA iniciada")
    logger.info(f"📁 Diretório temporário: {TEMP_DIR}")
    logger.info(f"🤖 Modelo IA: {MODEL}")
    logger.info(f"🔧 Usando Proxy TOTVS: {USE_PROXY}")
    logger.info(f"🔑 API Key configurada: {bool(OPENAI_API_KEY)}")
    
    if not client:
        logger.warning("⚠️ Cliente IA não foi inicializado no startup!")
        logger.info("💡 Use o endpoint /reinitialize_ai para tentar novamente")
        
        # Tentar inicializar novamente no startup
        logger.info("🔄 Tentando reinicializar cliente IA no startup...")
        global ai_initialized
        ai_initialized = initialize_ai_client()
        
        if ai_initialized:
            logger.info("✅ Cliente IA inicializado com sucesso no startup!")
        else:
            logger.error("❌ Falha na inicialização do cliente IA no startup")
    else:
        logger.info("✅ Cliente IA já estava inicializado!")

# ========================
# 🛑 SHUTDOWN EVENT
# ========================
@app.on_event("shutdown")
async def shutdown_event():
    """Evento executado no shutdown da aplicação"""
    logger.info("🛑 Encerrando API de Avaliação de IA...")
    
    # Limpar arquivos temporários
    try:
        import shutil
        if TEMP_DIR.exists():
            shutil.rmtree(TEMP_DIR)
            logger.info("🧹 Arquivos temporários removidos")
    except Exception as e:
        logger.warning(f"⚠️ Erro ao limpar arquivos temporários: {e}")
    
    logger.info("✅ API encerrada com sucesso")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api_avaliacao:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
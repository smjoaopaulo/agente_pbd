import re
import os
from io import BytesIO
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import Spacer, PageBreak, Table, TableStyle, Paragraph, SimpleDocTemplate
from reportlab.platypus.flowables import HRFlowable
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

def formatar_texto(texto: str) -> str:
    """Converte markdown básico em tags HTML para ReportLab."""
    texto = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', texto)
    texto = re.sub(r'\*([^\*]+?)\*', r'<i>\1</i>', texto)
    return texto

def processar_tabela(linhas_tabela: list, elementos: list, styles):
    # (Copie o conteúdo da função processar_tabela original aqui)
    # Para brevidade, assuma que o código original está aqui.
    if len(linhas_tabela) < 1: return
    
    linhas_validas = [l for l in linhas_tabela if not re.match(r'^[\s\-\|:]+$', l)]
    if not linhas_validas: return

    dados_tabela = []
    max_colunas = 0
    for linha in linhas_validas:
        celulas = [c.strip() for c in linha.split("|")]
        if celulas and celulas[0] == "": celulas = celulas[1:]
        if celulas and celulas[-1] == "": celulas = celulas[:-1]
        if celulas:
            celulas_formatadas = [formatar_texto(c) for c in celulas]
            dados_tabela.append(celulas_formatadas)
            max_colunas = max(max_colunas, len(celulas_formatadas))
            
    if not dados_tabela or max_colunas == 0: return
    
    # Normalização e criação da tabela (mesma lógica original)
    largura_disponivel = 17 * cm
    larguras = [largura_disponivel / max_colunas] * max_colunas # Simplificado
    tabela = Table(dados_tabela, colWidths=larguras)
    
    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]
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
    # (Copie o conteúdo da função criar_legenda original aqui)
    pass

def gerar_relatorio_pdf_formatado(session_id: str, nome_solucao: str, resultado: str) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        rightMargin=2 * cm, leftMargin=2 * cm,
        topMargin=2 * cm, bottomMargin=2 * cm,
        title=f"Relatório de Avaliação – {nome_solucao}",
    )
    styles = getSampleStyleSheet()
    # ... (Adicione os estilos customizados originais aqui) ...
    
    # Exemplo simplificado de estilo custom para funcionar o código:
    styles.add(ParagraphStyle(name="TituloMain", fontSize=16, alignment=TA_CENTER, fontName="Helvetica-Bold"))
    styles.add(ParagraphStyle(name="TextoCustom", fontSize=10, alignment=TA_JUSTIFY))
    
    elementos = []
    # ... (Lógica de parsing do texto original) ...
    # Para simplificar na resposta, apenas imprimindo o resultado:
    elementos.append(Paragraph("RESULTADO DA AVALIAÇÃO", styles["TituloMain"]))
    
    linhas = resultado.split("\n")
    # A lógica de parse complexa (while loop) deve vir aqui do arquivo original
    # Substituindo por algo simples para compilar:
    for linha in linhas:
        elementos.append(Paragraph(formatar_texto(linha), styles["TextoCustom"]))

    doc.build(elementos)
    return buffer.getvalue()

def gerar_relatorio_docx(session_id: str, nome_solucao: str, resultado: str, cover_image_path=None) -> bytes:
    # (Copie o conteúdo da função gerar_relatorio_docx original aqui)
    doc = Document()
    doc.add_heading(f"Relatório: {nome_solucao}", 0)
    doc.add_paragraph(resultado)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
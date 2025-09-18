import streamlit as st
import requests
import pandas as pd
import unicodedata
import os
import hashlib
import re
from io import BytesIO
from typing import Dict, List
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.enums import TA_CENTER
from datetime import datetime

# ---------------------------
# Configurações da Página
# ---------------------------
st.set_page_config(page_title="Agente PbD", layout="wide")
API_BASE_URL = "http://localhost:8000"

# ---------------------------
# Funções auxiliares
# ---------------------------
def normalizar_texto(texto: str) -> str:
    """Remove acentos e normaliza aspas para evitar erros no PDF."""
    if not texto:
        return ""
    texto = unicodedata.normalize('NFKD', texto)
    texto = texto.encode('ASCII', 'ignore').decode('ASCII')
    texto = texto.replace('"', '"').replace('"', '"').replace('’', "'").replace('‘', "'")
    return texto

def markdown_para_html(texto):
    """Converte **asteriscos** em <b> e mantém quebras de linha"""
    if not texto:
        return ""
    if texto.strip().startswith(('#', '##')):
        return texto
    texto = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", texto)
    texto = texto.replace('\n', '<br/>')
    return texto

def gerar_pdf_formulario_totvs(dados: Dict, titulo="Avaliação de Privacidade - PbD", logo_path=None) -> BytesIO:
    """Gera PDF estruturado sem forçar seções, mas aplicando estilos fixos"""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            rightMargin=2*cm, leftMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)

    # ----- Estilos -----
    styles = getSampleStyleSheet()
    style_normal = ParagraphStyle("CustomNormal", parent=styles["Normal"],
                                  fontName="Helvetica", fontSize=11,
                                  leading=14, spaceAfter=6)
    style_title = ParagraphStyle("CustomTitle", parent=styles["Heading1"],
                                 fontName="Helvetica-Bold", fontSize=18,
                                 alignment=TA_CENTER, spaceAfter=20, textColor="#002233")
    style_main_section = ParagraphStyle("MainSection", parent=styles["Heading1"],
                                        fontName="Helvetica-Bold", fontSize=16,
                                        spaceBefore=18, spaceAfter=10, textColor="#002233")
    style_subsection = ParagraphStyle("SubSection", parent=styles["Heading2"],
                                      fontName="Helvetica-Bold", fontSize=13,
                                      spaceBefore=10, spaceAfter=4, textColor="#002233")
    style_avaliacao = ParagraphStyle("Avaliacao", parent=styles["Normal"],
                                     fontName="Helvetica-Bold", fontSize=11,
                                     leading=14, spaceAfter=6, textColor="#D32F2F")
    style_bullet = ParagraphStyle("BulletPoint", parent=styles["Normal"],
                                  fontName="Helvetica", fontSize=11,
                                  leading=14, leftIndent=20, spaceAfter=3)
    style_metadata = ParagraphStyle("Metadata", parent=styles["Normal"],
                                    fontName="Helvetica-Bold", fontSize=12,
                                    spaceAfter=3, textColor="#002233")

    # ----- Construção do PDF -----
    elementos = []
    elementos.append(Paragraph(titulo, style_title))
    elementos.append(Spacer(1, 12))

    # Metadados
    elementos.append(Paragraph("Solução Avaliada:", style_metadata))
    elementos.append(Paragraph(normalizar_texto(dados.get("plataforma", "")), style_normal))
    elementos.append(Spacer(1, 8))

    elementos.append(Paragraph("Autor da Avaliação:", style_metadata))
    elementos.append(Paragraph(normalizar_texto(dados.get("autor", "")), style_normal))
    elementos.append(Spacer(1, 8))

    elementos.append(Paragraph("Fontes Consultadas:", style_metadata))
    elementos.append(Paragraph(normalizar_texto(dados.get("fontes", "")), style_normal))
    elementos.append(Spacer(1, 15))

    perguntas_respostas = dados.get("perguntas_respostas", [])
    if perguntas_respostas:
        resposta_completa = perguntas_respostas[0].get("resposta", "")
        secoes = resposta_completa.split("### ")

        for secao in secoes:
            if not secao.strip():
                continue
            linhas = secao.strip().split('\n')
            titulo_secao = re.sub(r"^#+\s*", "", linhas[0].strip())
            if titulo_secao:
                elementos.append(Paragraph(titulo_secao, style_main_section))

            conteudo = "\n".join(linhas[1:]).strip()
            if conteudo:
                paragrafos = conteudo.split("\n\n")
                for paragrafo in paragrafos:
                    if not paragrafo.strip():
                        continue

                    # Negrito marcado com **
                    if re.match(r"^\*\*(.+)\*\*$", paragrafo.strip()):
                        texto_bold = re.sub(r"^\*\*(.+)\*\*$", r"\1", paragrafo.strip())
                        elementos.append(Paragraph(texto_bold, style_avaliacao))
                        continue

                    # Subtítulo tipo "Algo:"
                    if ":" in paragrafo and not paragrafo.startswith(("-", "•")):
                        partes = paragrafo.split(":", 1)
                        if len(partes) == 2:
                            elementos.append(Paragraph(partes[0].strip(), style_subsection))
                            if partes[1].strip():
                                elementos.append(Paragraph(markdown_para_html(partes[1].strip()), style_normal))
                            continue

                    # Lista
                    if paragrafo.strip().startswith(("-", "•")):
                        for item in paragrafo.splitlines():
                            if item.strip().startswith(("-", "•")):
                                elementos.append(Paragraph(f"• {item[1:].strip()}", style_bullet))
                        continue

                    # Texto normal
                    elementos.append(Paragraph(markdown_para_html(paragrafo), style_normal))

            elementos.append(Spacer(1, 8))

    doc.build(elementos)
    buffer.seek(0)
    return buffer

# ---------------------------
# Estado da Sessão
# ---------------------------
estado_inicial = {
    "log_avaliacao": [], "historico_chat": [], "historico_pdf_chat": [],
    "resultado": None, "fontes": [], "textos_arquivos": [], "chatbot": False,
    "autor": None, "nome_solucao": None, "ultima_pergunta": None,
    "pergunta_processada": True, "session_id": None, "historico": []
}
for chave, valor in estado_inicial.items():
    if chave not in st.session_state:
        st.session_state[chave] = valor
if not st.session_state["session_id"]:
    st.session_state["session_id"] = f"session_{datetime.now().timestamp()}"

# ---------------------------
# Título Principal
# ---------------------------
st.title("🔍 Avaliação de Soluções de IA - Privacy by Design & Frameworks")

# ---------------------------
# Layout
# ---------------------------
col_form, col_chat = st.columns([2, 1])

# ---------------------------
# Formulário de Avaliação
# ---------------------------
with col_form:
    st.subheader("📝 Preencha o formulário de avaliação")
    nome_solucao = st.text_input("Nome da Solução de IA", key="nome_solucao",
                                 placeholder="Ex: Sistema de CRM, App Mobile, etc.")
    fontes_raw = st.text_area("Fontes de Informação (uma URL por linha)", height=150,
                              key="fontes_raw", placeholder="Cole aqui os links, documentos ou fontes...")
    arquivos = st.file_uploader("Upload de Arquivos (PDF, TXT, DOCX)", accept_multiple_files=True, key="arquivos")
    autor = st.text_input("Seu nome (autor da avaliação)", value="João Paulo Machado", key="autor")
    enviar = st.button("🚀 Enviar Avaliação")

    if enviar:
        fontes = [f.strip() for f in fontes_raw.splitlines() if f.strip()]
        textos_arquivos = []
        for arquivo in arquivos:
            try:
                textos_arquivos.append(f"Arquivo: {arquivo.name}")
            except Exception as e:
                st.warning(f"Erro ao ler {arquivo.name}: {e}")

        contexto_formulario = f"Nome da Solução de IA: {nome_solucao}\nAutor da Avaliação: {autor}\nFontes fornecidas: {'; '.join(fontes)}"
        textos_arquivos.insert(0, contexto_formulario)

        if not nome_solucao or not autor or not (fontes or textos_arquivos):
            st.error("Por favor, preencha todos os campos obrigatórios.")
        else:
            with st.spinner("⏳ Gerando avaliação..."):
                try:
                    payload = {"session_id": st.session_state["session_id"], "nome_solucao": nome_solucao, "fontes": fontes}
                    response = requests.post(f"{API_BASE_URL}/avaliar_privacidade", json=payload)
                    response.raise_for_status()
                    resultado = response.json().get("resultado")

                    st.success("✅ Avaliação concluída!")
                    st.markdown("### Resultado da Avaliação")
                    st.write(resultado)

                    if st.button("📄 Exportar Avaliação para PDF"):
                        dados_formulario = {
                            "plataforma": nome_solucao,
                            "fontes": '; '.join(fontes),
                            "autor": autor,
                            "perguntas_respostas": [{"pergunta": f"Avaliação da solução: {nome_solucao}", "resposta": resultado}]
                        }
                        pdf_bytes = gerar_pdf_formulario_totvs(dados_formulario, titulo="Avaliação de Privacidade - PbD")
                        st.download_button("📥 Download do PDF", data=pdf_bytes,
                                           file_name=f"avaliacao_{nome_solucao.replace(' ', '_')}.pdf", mime="application/pdf")

                    st.session_state["log_avaliacao"].append({
                        "timestamp": datetime.now().isoformat(), "nome_solucao": nome_solucao,
                        "autor": autor, "fontes": fontes, "textos_arquivos": textos_arquivos,
                        "resultado": resultado, "historico_chat": []
                    })
                    st.session_state["resultado"] = resultado
                    st.session_state["fontes"] = fontes
                    st.session_state["textos_arquivos"] = textos_arquivos
                    st.session_state["historico_chat"] = []
                    st.session_state["chatbot"] = True
                    st.session_state.historico.append({
                        "Pergunta": f"Plataforma: {nome_solucao} | Fontes: {'; '.join(fontes)}", "Resposta": resultado
                    })

                except Exception as e:
                    st.error(f"Erro ao conectar com a API: {e}")
                    if hasattr(e, 'response') and e.response is not None:
                        try:
                            error_detail = e.response.json()
                            st.error(f"Detalhes do erro: {error_detail}")
                        except:
                            st.error(f"Status code: {e.response.status_code}")

    if st.session_state.historico:
        st.subheader("📋 Histórico de Avaliações")
        df_hist = pd.DataFrame(st.session_state.historico)
        st.dataframe(df_hist)
        dados_formulario = {
            "plataforma": "Sistema de Avaliação PbD",
            "fontes": "Histórico de avaliações",
            "autor": autor or "Usuário",
            "perguntas_respostas": [{"pergunta": row['Pergunta'], "resposta": row['Resposta']} for _, row in df_hist.iterrows()]
        }
        pdf_bytes = gerar_pdf_formulario_totvs(dados_formulario, titulo="Histórico de Avaliação PbD")
        st.download_button("📄 Baixar PDF", data=pdf_bytes,
                           file_name="historico_avaliacao_pbd.pdf", mime="application/pdf")

# ---------------------------
# Chatbot
# ---------------------------
with col_chat:
    st.subheader("🤖 Chat com os Documentos")
    if st.session_state.get("chatbot", False):
        query = st.text_input("Pergunte algo sobre a solução ou avaliação:")
        if st.button("Enviar Pergunta") and query.strip():
            with st.spinner("💬 Gerando resposta..."):
                try:
                    payload = {"session_id": st.session_state["session_id"], "pergunta": query}
                    response = requests.post(f"{API_BASE_URL}/chat", json=payload)
                    response.raise_for_status()
                    resposta = response.json().get("resposta", "")
                    st.session_state["historico_chat"].append(("Você", query))
                    st.session_state["historico_chat"].append(("IA", resposta))
                    if st.session_state.get("log_avaliacao"):
                        st.session_state["log_avaliacao"][-1]["historico_chat"].append({
                            "timestamp": datetime.now().isoformat(), "user": query, "assistant": resposta
                        })
                except Exception as e:
                    st.error(f"Erro ao conectar com o chat: {e}")
        if st.session_state["historico_chat"]:
            st.subheader("💬 Histórico da Conversa")
            for autor_msg, msg in st.session_state["historico_chat"]:
                st.markdown(f"**👤 Você:** {msg}" if autor_msg == "Você" else f"**🤖 IA:** {msg}")
        else:
            st.info("Nenhuma conversa ainda. Faça uma pergunta!")
    else:
        st.info("📝 Preencha e envie o formulário para ativar o chat.")

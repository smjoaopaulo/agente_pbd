import streamlit as st
import requests
import pdfkit
import tempfile
from datetime import datetime
import os
from rag_chatbot import criar_chatbot, extrair_texto_arquivo

API_URL = "http://localhost:8000/avaliar_privacidade"

st.set_page_config(page_title="Avaliador de Soluções de IA", layout="wide")
st.title("🔍 Avaliação de Soluções de IA - Privacy by Design & Frameworks")

# Inicialização unificada do estado da aplicação
estado_inicial = {
    "log_avaliacao": [],
    "historico_chat": [],
    "historico_pdf_chat": [],
    "resultado": None,
    "fontes": [],
    "textos_arquivos": [],
    "chatbot": None,
    "autor": None,
    "nome_solucao": None,
    "ultima_pergunta": None,
    "pergunta_processada": True
}

for chave, valor in estado_inicial.items():
    if chave not in st.session_state:
        st.session_state[chave] = valor

# Layout em duas colunas
col_form, col_chat = st.columns([2, 1])

with col_form:
    st.subheader("📝 Preencha o formulário de avaliação")

    nome_solucao = st.text_input("Nome da Solução de IA", key="nome_solucao")
    fontes_raw = st.text_area("Fontes de Informação (uma URL por linha)", height=150, key="fontes_raw")
    arquivos = st.file_uploader("Upload de Arquivos (PDF, TXT, DOCX)", accept_multiple_files=True, key="arquivos")
    autor = st.text_input("Seu nome (autor da avaliação)", value="João Paulo Machado", key="autor")

    enviar = st.button("🚀 Enviar Avaliação")

    if enviar:
        fontes = [f.strip() for f in fontes_raw.splitlines() if f.strip()]
        textos_arquivos = []

        for arquivo in arquivos:
            try:
                texto = extrair_texto_arquivo(arquivo)
                textos_arquivos.append(texto)
            except Exception as e:
                st.warning(f"Erro ao ler {arquivo.name}: {e}")

        contexto_formulario = f"""
        Nome da Solução de IA: {nome_solucao}
        Autor da Avaliação: {autor}
        Fontes fornecidas: {'; '.join(fontes)}
        """

        textos_arquivos.insert(0, contexto_formulario)

        if not nome_solucao or not autor or not (fontes or textos_arquivos):
            st.error("Por favor, preencha todos os campos obrigatórios.")
        else:
            with st.spinner("⏳ Gerando avaliação..."):
                try:
                    payload = {"nome_solucao": nome_solucao, "fontes": fontes}
                    response = requests.post(API_URL, json=payload)
                    response.raise_for_status()
                    resultado = response.json().get("resultado")

                    st.success("✅ Avaliação concluída!")
                    st.markdown("### Resultado da Avaliação")
                    st.write(resultado)

                    # Armazena avaliação atual
                    avaliacao = {
                        "timestamp": datetime.now().isoformat(),
                        "nome_solucao": nome_solucao,
                        "autor": autor,
                        "fontes": fontes,
                        "textos_arquivos": textos_arquivos,
                        "resultado": resultado,
                        "historico_chat": []
                    }

                    st.session_state["log_avaliacao"].append(avaliacao)
                    st.session_state["resultado"] = resultado
                    st.session_state["fontes"] = fontes
                    st.session_state["textos_arquivos"] = textos_arquivos
                    #st.session_state["nome_solucao"] = nome_solucao
                    #st.session_state["autor"] = autor
                    st.session_state["historico_chat"] = []

                    st.session_state.chatbot = criar_chatbot(fontes, textos_arquivos)

                except Exception as e:
                    st.error(f"Erro ao conectar com a API: {e}")

    # Exportar para PDF
    if "resultado" in st.session_state and st.button("📄 Exportar Avaliação para PDF"):
        data_avaliacao = datetime.now().strftime("%d/%m/%Y %H:%M")
        fontes_html = "<br>".join(st.session_state["fontes"])

        html_content = f"""
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                h1 {{ text-align: center; color: #2C3E50; }}
                h2 {{ color: #34495E; }}
                .meta {{ font-size: 12px; color: #7F8C8D; }}
                .section {{ margin-bottom: 20px; }}
                pre {{ background: #F4F4F4; padding: 10px; border-radius: 5px; }}
            </style>
        </head>
        <body>
            <h1>Avaliação de Solução de IA</h1>
            <div class="meta">Data da Avaliação: {data_avaliacao}</div>
            <div class="meta">Autor: {st.session_state['autor']}</div>

            <h2>🔍 Solução Avaliada:</h2>
            <p>{st.session_state['nome_solucao']}</p>

            <h2>📚 Fontes Consultadas:</h2>
            <p>{fontes_html}</p>

            <h2>📋 Resultado da Avaliação:</h2>
            <pre>{st.session_state['resultado']}</pre>

            <footer><small>Gerado automaticamente pela Plataforma de Avaliação de Soluções de IA.</small></footer>
        </body>
        </html>
        """

        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
            pdfkit.from_string(html_content, tmp_file.name)
            tmp_file_path = tmp_file.name

        with open(tmp_file_path, "rb") as f:
            st.download_button(
                label="📥 Download do PDF com Metadados",
                data=f,
                file_name=f"Avaliacao_{st.session_state['nome_solucao']}.pdf",
                mime='application/pdf'
            )

        os.unlink(tmp_file_path)

with col_chat:
    st.subheader("🤖 Chat com os Documentos")

    if "chatbot" in st.session_state:
        query = st.text_input("Pergunte algo sobre a solução ou avaliação:")

        if query:
            with st.spinner("💬 Gerando resposta..."):
                resposta = st.session_state.chatbot.run(query)

                # Exibe no chat e armazena
                st.session_state["historico_chat"].append(("Você", query))
                st.session_state["historico_chat"].append(("IA", resposta))

                # Armazena no log da última avaliação
                if st.session_state.get("log_avaliacao"):
                    st.session_state["log_avaliacao"][-1]["historico_chat"].append({
                        "timestamp": datetime.now().isoformat(),
                        "user": query,
                        "assistant": resposta
                    })

        # Mostrar histórico do chat
        for autor, msg in reversed(st.session_state["historico_chat"]):
            st.chat_message("user" if autor == "Você" else "assistant").markdown(msg)
    else:
        st.info("Preencha e envie o formulário para ativar o chat.")

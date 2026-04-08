# 🛡️ Agente de Auditoria de Privacidade e IA

> **Automação de Compliance LGPD, NIST e AI Governance utilizando GenAI.**

Este projeto é um **Agente Inteligente** desenvolvido para auxiliar DPOs, CISOs e times de Compliance na avaliação rápida e técnica de soluções de Inteligência Artificial. Utilizando **LLMs (Large Language Models)** e técnicas de **RAG (Retrieval-Augmented Generation)**, o sistema analisa documentos (PDF, DOCX, TXT) e URLs para gerar relatórios detalhados de conformidade.

---

## 🚀 Funcionalidades Principais

* **📄 Análise Multiformato:** Upload e extração inteligente de textos de arquivos **PDF**, **DOCX** (incluindo tabelas complexas) e **TXT**, além de leitura de **URLs**.
* **⚖️ Auditoria Automatizada:** Avaliação baseada em frameworks robustos:
    * **LGPD (Privacy by Design):** Minimização, Finalidade, Transparência, Segurança.
    * **NIST Privacy Framework:** Identificar, Governar, Controlar, Proteger.
    * **NIST AI RMF:** Análise de Vieses, Explicabilidade e Segurança Adversarial.
* **💬 Chat Interativo (RAG):** Chatbot contextualizado que permite fazer perguntas específicas sobre os documentos analisados (ex: *"Onde os dados são armazenados segundo o documento?"*).
* **📊 Relatórios Executivos:** Geração automática de relatórios formatados em **PDF** e **DOCX** prontos para apresentação.
* **🧠 Memória de Sessão:** Histórico de avaliações e contexto mantido durante a navegação.

---

## 🛠️ Stack Tecnológico

### Frontend
* **Framework:** React + TypeScript (Vite)
* **Estilização:** Tailwind CSS + Typography Plugin
* **Ícones:** Lucide React
* **Comunicação:** Axios

### Backend & AI
* **API:** Python (FastAPI)
* **Orquestração de IA:** LangChain
* **Modelos Suportados:** OpenAI (GPT-4o/3.5) ou Google Gemini
* **Vector Store:** FAISS (para busca semântica e RAG)
* **Processamento de Documentos:** `python-docx` (Word), `PyMuPDF` (PDF), `WebBaseLoader` (URLs)

---

## ⚙️ Pré-requisitos

Antes de começar, certifique-se de ter instalado:
* [Node.js](https://nodejs.org/) (v18+)
* [Python](https://www.python.org/) (v3.10+)
* Chave de API (OpenAI ou Google Gemini)

---

## 🏃‍♂️ Como Rodar o Projeto

### 1. Configurando o Backend

Abra o terminal, navegue até a pasta do backend e crie um ambiente virtual:

```bash
cd backend
python -m venv .venv

# Windows
.venv\Scripts\activate
# Linux/Mac
source .venv/bin/activate

Instale as dependências do projeto:

Bash

pip install -r requirements.txt
Crie um arquivo chamado .env dentro da pasta backend e adicione sua chave de API:

Snippet de código

OPENAI_API_KEY="sua-chave-aqui"
# Se usar proxy ou configurações específicas, adicione aqui
Inicie o servidor Python:

Bash

python main.py
O backend rodará em http://localhost:8000

2. Configurando o Frontend
Abra um novo terminal na raiz do projeto (fora da pasta backend):

Bash

npm install
Inicie a aplicação React:

Bash

npm run dev
O frontend rodará em http://localhost:5173 (ou porta similar)

🧩 Estrutura do Projeto
Plaintext

├── backend/
│   ├── routers/            # Endpoints da API (avaliação, chat, upload)
│   ├── rag_chatbot.py      # Lógica de RAG e extração de arquivos
│   ├── ai_manager.py       # Gerenciamento dos clientes de IA
│   ├── report_generator.py # Geração de PDF/DOCX
│   └── main.py             # Entry point do FastAPI
├── src/
│   ├── App.tsx             # Componente principal e UI
│   └── ...
└── README.md
🤝 Contribuição
Contribuições são bem-vindas! Sinta-se à vontade para abrir issues ou enviar pull requests para melhorias na análise de documentos ou novos frameworks de compliance.

📄 Licença
Este projeto é de uso interno/privado.

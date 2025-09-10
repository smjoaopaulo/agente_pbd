from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Dict
import os
from dotenv import load_dotenv

# ========================
# 🔑 CONFIGURAÇÕES INICIAIS
# ========================
load_dotenv()

USE_PROXY = True
api_key = os.getenv("OPENAI_API_KEY")

if not api_key:
    raise ValueError("API Key não definida. Configure a variável 'OPENAI_API_KEY' no .env ou ambiente.")

# Configura cliente Claude (via proxy ou diretamente)
if USE_PROXY:
    import openai
    client = openai.OpenAI(
        base_url="https://proxy.dta.totvs.ai",
        api_key=api_key
    )
    model = "claude-3-7-sonnet"
else:
    from anthropic import Anthropic
    client = Anthropic(api_key=api_key)
    model = "claude-3-sonnet-20240229"

# =====================
# 🚀 INICIALIZAÇÃO API
# =====================
app = FastAPI(title="API de Avaliação de Soluções de IA - Privacidade & Segurança")

# ========================
# 🧠 MODELOS DE REQUISIÇÃO
# ========================
class AvaliacaoRequest(BaseModel):
    session_id: str
    nome_solucao: str
    fontes: List[str]

class ChatRequest(BaseModel):
    session_id: str
    pergunta: str

# ==========================
# 💬 HISTÓRICO DE CONVERSAS
# ==========================
historico_conversas: Dict[str, List[Dict[str, str]]] = {}

# =============================
# 📘 FUNÇÃO DE GERAÇÃO DE PROMPT
# =============================
def gerar_prompt_avaliacao(nome_solucao: str, fontes: List[str]) -> str:
    fontes_texto = "\n".join(fontes)
    return f"""
Você é um especialista em privacidade de dados e conformidade regulatória. 
Com base nas informações fornecidas sobre a solução **{nome_solucao}** e nas fontes abaixo, elabore um documento analítico estruturado, seguindo rigorosamente os campos descritos.

### Fontes da Avaliação
{fontes_texto}

### 1. Informações Básicas
- Nome da Solução: {nome_solucao}
- Fornecedor:
- Finalidade do Uso:
- Tipo de Dados Tratados (ex: pessoais, sensíveis, biométricos):
- Local de Processamento dos Dados:
- Suboperadores Envolvidos:

### 2. Privacy by Design
Explique como a solução lida com:
- Minimização e finalidade do tratamento de dados
- Políticas de retenção e descarte
- Pseudonimização/anonimização
- Consentimento e transparência
- Acesso e controle de dados
- Logs, replay e correções

### 3. NIST Privacy Framework
Monte uma tabela com colunas:
(Subcategoria | Descrição | Grau de Aderência pela Solução).
Inclua subcategorias como:
CT.DP-P1, CT.DP-P2, GV.PR-P1, ID.RA-P4, CT.DP-P6, CM.AW-P3

### 4. NIST AI Risk Management Framework (AI RMF)
Avalie cada domínio com parágrafo explicativo:
- GOV (Governança)
- MAP (Mapeamento)
- MEA (Medição)
- MAN (Gerenciamento)

### 5. Classificação de Riscos
Liste os riscos mais críticos, em tabela com:
(Risco Identificado | Criticidade – Alta/Média/Baixa | Controles Recomendados).
Exemplos: Logs de conversas, Transferência internacional, Suboperadores, Falta de DPIA, Falta de auditoria.

### 6. Sugestões Contratuais
Liste cláusulas recomendadas para mitigar riscos:
- Auditoria
- Notificação de incidentes
- Responsabilidade solidária
- Registro de operações
- Retenção limitada
- Veto a subprocessadores
- Cláusulas SCC (transferência internacional)

### 7. Conclusão
Apresente uma conclusão clara sobre a solução:
- Aprovada
- Aprovada com ressalvas
- Reprovada  
Justifique com base nos pontos anteriores.
"""

# =====================
# ✅ ENDPOINTS DA API
# =====================

@app.get("/")
def home():
    return {"msg": "🚀 API de Avaliação de Soluções de IA está rodando. Confira /docs para a documentação."}

@app.post("/avaliar_privacidade")
def avaliar_privacidade(request: AvaliacaoRequest):
    prompt = gerar_prompt_avaliacao(request.nome_solucao, request.fontes)

    historico = historico_conversas.setdefault(request.session_id, [])
    historico.append({"role": "user", "content": prompt})

    if USE_PROXY:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": "Você é um especialista em privacidade e segurança de dados."}] + historico,
            max_tokens=6000,
            temperature=0.3,
        )
        resultado = response.choices[0].message.content
    else:
        response = client.messages.create(
            model=model,
            max_tokens=6000,
            messages=historico,
        )
        resultado = response.content[0].text

    historico.append({"role": "assistant", "content": resultado})
    return {"resultado": resultado}

@app.post("/chat")
def chat(request: ChatRequest):
    if not request.session_id:
        raise HTTPException(status_code=400, detail="session_id é obrigatório")

    historico = historico_conversas.setdefault(request.session_id, [])
    historico.append({"role": "user", "content": request.pergunta})

    if USE_PROXY:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": "Você é um especialista em privacidade e segurança de dados."}] + historico,
            max_tokens=1000,
            temperature=0.3,
        )
        resposta = response.choices[0].message.content
    else:
        response = client.messages.create(
            model=model,
            max_tokens=1000,
            messages=historico,
        )
        resposta = response.content[0].text

    historico.append({"role": "assistant", "content": resposta})
    return {
        "resposta": resposta,
        "historico": historico[-10:],  # últimos 10 trocas
    }

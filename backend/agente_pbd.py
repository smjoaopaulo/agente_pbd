import os
import json
from dotenv import load_dotenv
from datetime import datetime

load_dotenv()

USE_PROXY = os.getenv("USE_PROXY", "true").strip().lower() in {"1", "true", "yes", "on"}
api_key = os.getenv("OPENAI_API_KEY")

if not api_key:
    raise ValueError("API Key não definida. Configure a variável 'OPENAI_API_KEY' no .env ou ambiente.")

# Configuração do client
if USE_PROXY:
    import openai
    client = openai.OpenAI(
        base_url='https://proxy.dta.totvs.ai',
        api_key=api_key
    )
    model = "claude-3-7-sonnet"
else:
    from anthropic import Anthropic
    client = Anthropic(api_key=api_key)
    model = "claude-3-sonnet-20240229"

# Caminho do histórico
HISTORICO_PATH = "historico_avaliacoes.json"

def gerar_prompt_avaliacao(nome_solucao: str, fontes: list[str]) -> str:
    fontes_texto = "\n".join(fontes)
    prompt = f"""
**Prompt para Avaliação de Soluções de IA (PbD + NIST PF + AI RMF)**

Avalie a solução de IA **{nome_solucao}** com base nos seguintes critérios:

### Privacy by Design
- Mecanismos técnicos e organizacionais para proteger a privacidade desde a concepção:
    - Minimização e finalidade de dados
    - Retenção e descarte
    - Pseudonimização/anonymização
    - Consentimento e transparência
    - Acesso e controle de dados
    - Logs, replay e correções (se aplicável)

### NIST Privacy Framework
- Subcategorias relevantes e aderência:
    - Políticas de tratamento de dados (CT.DP-P1)
    - Minimização (CT.DP-P2)
    - Localização e transferência internacional (GV.PR-P1)
    - Gerenciamento de terceiros (ID.RA-P4)
    - Retenção e exclusão (CT.DP-P6)
    - Transparência com titulares (CM.AW-P3)

### NIST AI RMF
- Práticas associadas aos domínios:
    - GOV: governança e responsabilidade sobre a IA
    - MAP: mapeamento de riscos e dados
    - MEA: medidas técnicas e controle de desempenho
    - MAN: monitoramento e melhoria contínua

### Classificação dos Riscos
- Classifique os riscos por criticidade (Alta, Média, Baixa):
    - Logs de conversas
    - Transferência internacional
    - Uso de suboperadores
    - Falta de DPIA ou avaliação de impacto
    - Falta de controle de acesso ou auditoria

### Controles Recomendados
- Sugira controles e cláusulas contratuais (ex.: cláusulas SCC, veto a terceiros, retenção limitada)

### Fonte da avaliação
{fontes_texto}
"""
    return prompt


def salvar_historico(nome_solucao: str, fontes: list[str], resultado: str):
    registro = {
        "nome_solucao": nome_solucao,
        "fontes": fontes,
        "resultado": resultado,
        "data": datetime.now().isoformat()
    }

    historico = []
    if os.path.exists(HISTORICO_PATH):
        with open(HISTORICO_PATH, "r", encoding="utf-8") as f:
            try:
                historico = json.load(f)
            except json.JSONDecodeError:
                pass  # inicia como lista vazia se o JSON estiver quebrado

    historico.append(registro)

    with open(HISTORICO_PATH, "w", encoding="utf-8") as f:
        json.dump(historico, f, ensure_ascii=False, indent=4)


def avaliar_solucao_privacidade(nome_solucao: str, fontes: list[str]) -> str:
    prompt = gerar_prompt_avaliacao(nome_solucao, fontes)
    try:
        if USE_PROXY:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "Você é um especialista em privacidade e segurança de dados, focado em Privacy by Design e frameworks de risco."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=2000,
                temperature=0.3
            )
            resultado = response.choices[0].message.content
        else:
            response = client.messages.create(
                model=model,
                max_tokens=2000,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            resultado = response.content[0].text
    except Exception as e:
        resultado = f"Erro ao consultar IA: {e}"
    salvar_historico(nome_solucao, fontes, resultado)
    return resultado


# Teste standalone
if __name__ == "__main__":
    nome_solucao = "Exemplo.AI"
    fontes = [
        "https://exemplo.ai/privacy-policy",
        "https://exemplo.ai/docs/data-handling"
    ]

    resultado = avaliar_solucao_privacidade(nome_solucao, fontes)
    print("\n--- Resultado da Avaliação ---\n")
    print(resultado)

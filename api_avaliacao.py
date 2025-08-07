from fastapi import FastAPI
from pydantic import BaseModel
from typing import List
import os
from dotenv import load_dotenv

load_dotenv()

USE_PROXY = True
api_key = os.getenv("OPENAI_API_KEY")

if not api_key:
    raise ValueError("API Key não definida. Configure a variável 'OPENAI_API_KEY' no .env ou ambiente.")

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


app = FastAPI(title="API de Avaliação de Soluções de IA - Privacidade & Segurança")

class AvaliacaoRequest(BaseModel):
    nome_solucao: str
    fontes: List[str]


def gerar_prompt_avaliacao(nome_solucao: str, fontes: list[str]) -> str:
    fontes_texto = "\n".join(fontes)
    return f"""
:cérebro: **Prompt para Avaliação de Soluções de IA (PbD + NIST PF + AI RMF)**

Avalie a solução de IA **{nome_solucao}** com base nos critérios abaixo e me responda de maneira completa:

### Privacy by Design
- Minimização e finalidade de dados
- Retenção e descarte
- Pseudonimização/anonymização
- Consentimento e transparência
- Acesso e controle de dados
- Logs, replay e correções (se aplicável)

### NIST Privacy Framework
- CT.DP-P1, CT.DP-P2, GV.PR-P1, ID.RA-P4, CT.DP-P6, CM.AW-P3

### NIST AI RMF
- GOV, MAP, MEA, MAN

### Classificação dos Riscos
- Logs de conversas
- Transferência internacional
- Uso de suboperadores
- Falta de DPIA
- Falta de controle de acesso ou auditoria

### Controles Recomendados
- Cláusulas SCC, veto a terceiros, retenção limitada

### Fonte da avaliação
{fontes_texto}
"""


@app.post("/avaliar_privacidade")
def avaliar_privacidade(request: AvaliacaoRequest):
    prompt = gerar_prompt_avaliacao(request.nome_solucao, request.fontes)

    if USE_PROXY:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "Você é um especialista em privacidade e segurança de dados."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=6000,
            temperature=0.3
        )
        resultado = response.choices[0].message.content
    else:
        response = client.messages.create(
            model=model,
            max_tokens=6000,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )
        resultado = response.content[0].text

    return {"resultado": resultado}

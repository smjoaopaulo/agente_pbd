import httpx
import json

url = "http://localhost:8000/avaliar_privacidade"

payload = {
    "session_id": "teste-terminal-01",
    "nome_solucao": "Sistema de Reconhecimento Facial na Portaria",
    "fontes": [
        "O sistema captura a geometria facial de visitantes e funcionários.",
        "Os dados biométricos são enviados para um servidor cloud nos EUA.",
        "O usuário assina um termo de consentimento genérico na entrada."
    ]
}

print(f"⏳ Enviando requisição para {url}...")
print(f"📦 Payload: {json.dumps(payload, indent=2, ensure_ascii=False)}")

try:
    # Aumentei o timeout pois a IA pode demorar para gerar o relatório completo
    response = httpx.post(url, json=payload, timeout=120.0)
    
    if response.status_code == 200:
        data = response.json()
        print("\n✅ SUCESSO! Relatório gerado:")
        print("="*50)
        print(data["resultado"][:500] + "... (texto truncado)")
        print("="*50)
        print(f"Tokens usados (estimado/se disponível): {data.get('tokens_utilizados')}")
    else:
        print(f"\n❌ ERRO NA API: {response.status_code}")
        print(response.text)

except Exception as e:
    print(f"\n❌ Falha na conexão: {e}")
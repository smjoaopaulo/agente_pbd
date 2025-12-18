import socket
import sys

# O endereço da proxy que estamos tentando acessar
HOST = "proxy.dta.totvs.ai"
PORT = 443

print(f"--- INICIANDO DIAGNÓSTICO DE REDE ---")
print(f"Alvo: {HOST}:{PORT}")

# 1. Teste de DNS
print(f"\n1. Testando resolução de DNS...")
try:
    ip = socket.gethostbyname(HOST)
    print(f"✅ DNS SUCESSO: {HOST} resolve para {ip}")
except socket.gaierror as e:
    print(f"FALHA DNS: Não foi possível encontrar o IP para {HOST}.")
    print(f"   Erro: {e}")
    print("   -> Verifique se você está conectado à VPN ou rede correta.")
    sys.exit(1)

# 2. Teste de Conexão TCP
print(f"\n2. Testando conexão TCP na porta {PORT}...")
try:
    sock = socket.create_connection((HOST, PORT), timeout=5)
    sock.close()
    print(f"✅ CONEXÃO TCP SUCESSO: A porta está aberta e acessível.")
except TimeoutError:
    print(f"FALHA TCP: Tempo limite esgotado (Timeout).")
    print("   -> Provavelmente um FIREWALL está bloqueando a saída ou o servidor não responde.")
except ConnectionRefusedError:
    print(f"FALHA TCP: Conexão recusada.")
    print("   -> O servidor existe, mas não aceitou a conexão na porta 443.")
except Exception as e:
    print(f"FALHA TCP: {e}")

print("\n--- FIM DO DIAGNÓSTICO ---")
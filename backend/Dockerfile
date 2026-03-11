FROM python:3.10-slim

WORKDIR /app

# Instala dependências de sistema
RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# 1. Copia os requisitos especificando a pasta
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2. Copia o conteúdo da pasta backend para a raiz /app do container
COPY backend/ .

# Porta interna
EXPOSE 8080

# O uvicorn agora achará o main:app diretamente em /app
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
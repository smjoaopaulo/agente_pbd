FROM python:3.10-slim

WORKDIR /app

# Instala dependências de sistema para o PyMuPDF e outras libs
RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copia os requisitos e instala
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia todo o resto do código
COPY . .

# Porta que o FastAPI usa
EXPOSE 8080

# Comando para rodar a API (ajustado para o seu main.py)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]

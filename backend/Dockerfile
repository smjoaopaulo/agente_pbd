FROM python:3.10-slim

WORKDIR /app

# 1. Instala apenas o essencial para compilar pacotes Python
RUN apt-get update && apt-get install -y \
    build-essential \
    wget \
    && rm -rf /var/lib/apt/lists/*

# 2. Instala os requisitos do Python
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 3. INSTALA O CHROMIUM E AS DEPENDÊNCIAS DE SISTEMA (Mágica do Playwright)
# O comando 'install-deps' identifica e instala as libs corretas para o Debian Trixie
RUN playwright install chromium
RUN playwright install-deps chromium

# 4. Copia o restante do código
COPY backend/ .

EXPOSE 8080

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
FROM node:20-slim
WORKDIR /app

# Garanta que estamos pegando os arquivos da subpasta frontend
COPY frontend/package*.json ./
RUN npm install

# Copia o restante do conteúdo da pasta frontend
COPY frontend/ .

# Agora o npm run build deve encontrar o script
RUN npm run build

EXPOSE 5173

# Comando para rodar
CMD ["npm", "run", "preview", "--", "--host", "0.0.0.0", "--port", "5173"]
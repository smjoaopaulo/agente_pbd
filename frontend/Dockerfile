FROM node:20-slim

WORKDIR /app

# Copia os arquivos de dependências primeiro (otimiza o cache)
COPY package*.json ./

# Instala as dependências
RUN npm install

# Copia o restante do código da pasta frontend
COPY . .

# Faz o build do projeto Vite
RUN npm run build

# Expõe a porta padrão do Vite Preview
EXPOSE 5173

# Comando para rodar o servidor de visualização do Vite na nuvem
CMD ["npm", "run", "preview", "--", "--host", "0.0.0.0", "--port", "5173"]
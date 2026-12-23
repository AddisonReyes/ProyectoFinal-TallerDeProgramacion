FROM node:22-alpine
WORKDIR /app
COPY package*.json ./
RUN npm ci && sha256sum package-lock.json | cut -d ' ' -f 1 > node_modules/.package-lock.sha256
COPY . .
EXPOSE 3000
CMD ["sh", "./docker-entrypoint.sh"]

# Imagen de desarrollo: el código se monta desde el host (ver compose.yaml).
FROM node:24-slim

WORKDIR /app

# Dependencias primero, para aprovechar la caché de capas.
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev"]

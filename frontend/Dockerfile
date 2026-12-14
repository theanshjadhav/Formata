FROM node:24-slim
WORKDIR /srv
COPY package*.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build -- --webpack
USER node
CMD ["npm","start"]

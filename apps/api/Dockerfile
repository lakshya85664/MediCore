FROM node:24-alpine
WORKDIR /app
COPY package.json ./
RUN npm install --no-audit --no-fund
COPY src ./src
USER node
EXPOSE 4200
CMD ["npm","start"]

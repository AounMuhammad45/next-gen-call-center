FROM node:22-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci || npm install
COPY . .
ARG VITE_API_BASE_URL=/api/v1
ARG VITE_ASTERISK_WSS_URL=wss://dialer.example.com/ws-asterisk
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
ENV VITE_ASTERISK_WSS_URL=$VITE_ASTERISK_WSS_URL
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=builder /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]

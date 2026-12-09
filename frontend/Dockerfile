FROM node:22-alpine AS build
WORKDIR /build
COPY package*.json ./
RUN npm ci
COPY . .
ARG PORTAL=passenger
RUN npm run build:${PORTAL} && cp dist/${PORTAL}/${PORTAL}.html dist/${PORTAL}/index.html && cp -R dist/${PORTAL} /output
FROM nginx:1.28-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /output /usr/share/nginx/html

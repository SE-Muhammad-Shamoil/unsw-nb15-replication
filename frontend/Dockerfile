# build stage
FROM node:26-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci --no-audit --no-fund --fetch-retries=8 --fetch-timeout=180000 --fetch-retry-maxtimeout=180000
COPY . .
RUN npx ng build

# serve stage (static files, same kind of output GitHub Pages serves)
FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/frontend/browser /usr/share/nginx/html
EXPOSE 80

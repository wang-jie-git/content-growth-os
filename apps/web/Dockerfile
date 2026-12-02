FROM node:22-slim AS build
ARG VITE_APP_VERSION=1.0.0-rc12
ENV VITE_APP_VERSION=${VITE_APP_VERSION}
RUN npm i -g pnpm@10
WORKDIR /app
COPY package.json pnpm-lock.yaml* ./
RUN pnpm install --frozen-lockfile || pnpm install
COPY . .
RUN pnpm build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

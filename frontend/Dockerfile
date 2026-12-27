# syntax=docker/dockerfile:1

FROM node:22-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci

COPY . .

ARG VITE_API_BASE_URL
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL

RUN npm run build


FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime

ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL} \
    PORT=8080

USER root

RUN rm -rf /usr/share/nginx/html/*

COPY --from=build --chown=101:101 /app/dist /usr/share/nginx/html
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY nginx/security-headers.conf.template /etc/nginx/templates/snippets/security-headers.conf.template
COPY nginx/15-derive-csp-origins.envsh /docker-entrypoint.d/15-derive-csp-origins.envsh

RUN sed -i 's/\r$//' \
        /docker-entrypoint.d/15-derive-csp-origins.envsh \
        /etc/nginx/templates/default.conf.template \
        /etc/nginx/templates/snippets/security-headers.conf.template \
    && chmod 0755 /docker-entrypoint.d/15-derive-csp-origins.envsh \
    && chown -R 101:101 /etc/nginx/templates /usr/share/nginx/html /etc/nginx/conf.d

USER 101

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD ["sh", "-c", "wget -q -O /dev/null http://127.0.0.1:${PORT:-8080}/healthz || exit 1"]

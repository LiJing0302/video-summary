ARG NODE_BASE_IMAGE=node:22-bookworm-slim
FROM ${NODE_BASE_IMAGE}

ENV DEBIAN_FRONTEND=noninteractive
ENV NEXT_TELEMETRY_DISABLED=1
ENV APP_TMP_DIR=/tmp/video-copy-analyzer

ARG NPM_REGISTRY=https://registry.npmjs.org
ARG HTTP_PROXY
ARG HTTPS_PROXY
ARG ALL_PROXY
ARG NO_PROXY
ARG http_proxy
ARG https_proxy
ARG all_proxy
ARG no_proxy

ENV HTTP_PROXY=${HTTP_PROXY}
ENV HTTPS_PROXY=${HTTPS_PROXY}
ENV ALL_PROXY=${ALL_PROXY}
ENV NO_PROXY=${NO_PROXY}
ENV http_proxy=${http_proxy}
ENV https_proxy=${https_proxy}
ENV all_proxy=${all_proxy}
ENV no_proxy=${no_proxy}

WORKDIR /app

COPY package.json package-lock.json ./
COPY web/package.json web/package.json

RUN npm config set registry ${NPM_REGISTRY} && \
    npm config set fund false && \
    npm config set audit false && \
    npm ci --no-fund --no-audit

COPY shared ./shared
COPY web ./web
COPY scripts ./scripts
COPY worker ./worker

WORKDIR /app/web
EXPOSE 3000
RUN npm run build
CMD ["npm", "run", "start"]

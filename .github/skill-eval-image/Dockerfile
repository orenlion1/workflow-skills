FROM node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202
RUN apt-get update -qq \
  && apt-get install -y -qq --no-install-recommends ca-certificates git python3 \
  && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/claude
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund && ln -s /opt/claude/node_modules/.bin/claude /usr/local/bin/claude
ARG RELAY_URL
ENV ANTHROPIC_BASE_URL=$RELAY_URL DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
WORKDIR /

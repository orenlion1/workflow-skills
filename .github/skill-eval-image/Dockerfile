FROM node:26-bookworm-slim@sha256:91800df00693b328158b9ed5ed77eb28d63afdba500fed37789eed57dc17e214
RUN apt-get update -qq \
  && apt-get install -y -qq --no-install-recommends ca-certificates git python3 \
  && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/claude
COPY package.json package-lock.json ./
# Run only Claude Code's own install step, which puts its native binary in place.
RUN npm ci --ignore-scripts --no-audit --no-fund \
  && node node_modules/@anthropic-ai/claude-code/install.cjs \
  && ln -s /opt/claude/node_modules/.bin/claude /usr/local/bin/claude
ARG RELAY_URL
ENV ANTHROPIC_BASE_URL=$RELAY_URL DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
USER node
WORKDIR /

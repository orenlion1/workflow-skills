FROM node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202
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

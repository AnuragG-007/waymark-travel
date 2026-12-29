FROM node:24-bookworm-slim AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/app app
COPY frontend/public public
COPY frontend/next.config.mjs frontend/postcss.config.mjs frontend/tsconfig.json ./
ENV WAYMARK_API_ORIGIN=http://api:8000 NEXT_TELEMETRY_DISABLED=1
RUN npm run build && npm prune --omit=dev

FROM node:24-bookworm-slim
WORKDIR /app
COPY --from=build --chown=node:node /app /app
ENV NODE_ENV=production WAYMARK_API_ORIGIN=http://api:8000 NEXT_TELEMETRY_DISABLED=1
USER node
CMD ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "0.0.0.0"]

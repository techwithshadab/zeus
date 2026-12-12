# syntax=docker/dockerfile:1.7
FROM node:22-bookworm-slim AS base
ENV PNPM_HOME=/pnpm PATH=/pnpm:$PATH NEXT_TELEMETRY_DISABLED=1
RUN corepack enable

FROM base AS deps
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN --mount=type=cache,id=pnpm,target=/pnpm/store pnpm install --frozen-lockfile

FROM base AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN pnpm build

FROM node:22-bookworm-slim AS runtime
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
WORKDIR /app
RUN groupadd --system --gid 10001 stoop && useradd --system --uid 10001 --gid stoop stoop
COPY --from=build --chown=stoop:stoop /app/.next/standalone ./
COPY --from=build --chown=stoop:stoop /app/.next/static ./.next/static
COPY --from=build --chown=stoop:stoop /app/public ./public
USER stoop
EXPOSE 3000
CMD ["node", "server.js"]

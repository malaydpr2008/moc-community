FROM node:22-alpine

WORKDIR /repo

RUN corepack enable && corepack prepare pnpm@latest --activate

COPY pnpm-workspace.yaml ./
COPY apps/web/package.json ./apps/web/package.json
COPY packages/api-client/package.json ./packages/api-client/package.json

RUN pnpm install

COPY apps/web ./apps/web
COPY packages/api-client ./packages/api-client

WORKDIR /repo/apps/web
EXPOSE 3000

CMD ["pnpm", "dev"]

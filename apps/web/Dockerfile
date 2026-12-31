# The web app, built and served the way production serves it: plain files,
# with /api forwarded to the API. Used by compose.local.yml. (In Azure, Static
# Web Apps serves the same built files; Caddy stands in for it locally.)
# Build from apps/web:  docker build -t casetrack-web .

FROM node:26-slim AS build
# The same pnpm as package.json's packageManager (Node 26 no longer ships
# corepack, which would otherwise read it from there).
RUN npm install --global pnpm@12.31.0
WORKDIR /web
# Dependencies first, on their own layer: they only reinstall when the lock
# file changes. --frozen-lockfile fails if it's out of date, as in CI.
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN --mount=type=cache,target=/root/.local/share/pnpm/store \
    pnpm install --frozen-lockfile
COPY . .
# Type-checks, then writes the finished site to dist/.
RUN pnpm build

FROM caddy:2
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /web/dist /srv

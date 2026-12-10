# Next.js app (apps/web) as a static export, served by nginx; /api is proxied to the API container.
# Build context: repo root (the app imports packages/api-client).
FROM node:20-alpine AS build
WORKDIR /repo
COPY packages ./packages
COPY apps/web/package.json apps/web/package-lock.json ./apps/web/
RUN cd apps/web && npm ci
COPY apps/web ./apps/web
RUN cd apps/web && npm run build

FROM nginx:1.27-alpine
COPY infrastructure/docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /repo/apps/web/out /usr/share/nginx/html
EXPOSE 8080

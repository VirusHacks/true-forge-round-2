# MSME Close Desk (Next.js). NEXT_PUBLIC_TRUEFORGE_URL is baked in at build: the URL the browser uses for TrueForge.
FROM node:22-slim AS build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web .
ARG NEXT_PUBLIC_TRUEFORGE_URL=http://localhost:8790
ENV NEXT_PUBLIC_TRUEFORGE_URL=$NEXT_PUBLIC_TRUEFORGE_URL HARNESS_URL=http://harness:8765
RUN npm run build

FROM node:22-slim
WORKDIR /web
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build /web/.next/standalone ./
COPY --from=build /web/.next/static ./.next/static
COPY --from=build /web/public ./public
EXPOSE 3000
CMD ["node", "server.js"]

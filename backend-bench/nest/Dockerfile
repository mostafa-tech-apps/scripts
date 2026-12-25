ARG BUILD_IMAGE=node:22-slim
FROM ${BUILD_IMAGE} AS build
WORKDIR /src
COPY package.json package-lock.jso[n] ./
RUN npm install
COPY tsconfig.json ./
COPY src ./src
RUN npm run build && npm prune --omit=dev

FROM node:22-slim
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /src/node_modules ./node_modules
COPY --from=build /src/package.json ./
COPY --from=build /src/dist ./dist
CMD ["node", "dist/main.js"]

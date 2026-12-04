# Build the React app, then serve the static files with nginx. nginx also
# proxies /api to the backend container, so the browser only ever talks to
# one origin (no CORS issues in the deployed setup).
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
# Build-time admin token, inlined by Vite into the bundle (see lib/api.js).
# Defaults to the documented dev value; override with a build arg.
ARG VITE_ADMIN_TOKEN=change-me
COPY . .
RUN npm run build

FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]

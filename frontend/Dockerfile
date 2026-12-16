FROM public.ecr.aws/docker/library/node:24-alpine AS build
WORKDIR /app
ARG VITE_API_URL=/api/v1
ENV VITE_API_URL=${VITE_API_URL}
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM public.ecr.aws/docker/library/nginx:1.29-alpine AS runtime
COPY --from=build --chown=nginx:nginx /app/dist /usr/share/nginx/html
COPY --chown=nginx:nginx nginx.conf /etc/nginx/conf.d/default.conf
# The official Alpine image uses /run/nginx.pid. The unprivileged runtime
# cannot write there, so force the master PID file into a writable directory.
RUN sed -i -E 's|^[[:space:]]*pid[[:space:]]+[^;]+;|pid /tmp/nginx.pid;|' /etc/nginx/nginx.conf \
    && sed -i 's|/run/nginx.pid|/tmp/nginx.pid|g' /etc/nginx/nginx.conf \
    && grep -Fq 'pid /tmp/nginx.pid;' /etc/nginx/nginx.conf \
    && mkdir -p /tmp/client_temp /tmp/proxy_temp /tmp/fastcgi_temp /tmp/uwsgi_temp /tmp/scgi_temp \
    && chown -R 101:101 /usr/share/nginx/html /etc/nginx/conf.d /var/cache/nginx /var/run \
    && rm -f /tmp/nginx.pid \
    && chmod 1777 /tmp \
    && nginx -t
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
USER 101:101
CMD ["nginx", "-g", "daemon off;"]

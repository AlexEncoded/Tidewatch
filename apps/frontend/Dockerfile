FROM ghcr.io/nginx/nginx-unprivileged:1.31.11-alpine3.24-slim@sha256:bbe2a77dfa00129a3a321f4589d1c2c21d5ffb4be1d7912cca6a596e9357c957

USER root
RUN apk upgrade --no-cache

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html app.js sensor-format.js styles.css /usr/share/nginx/html/

USER 101

EXPOSE 8080

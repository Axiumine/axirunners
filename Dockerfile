# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Giovanni Manzoni

# The locked, hash-checked dependencies. Alpine's py3-prometheus-client is not used: it pulls in Twisted, and with it
# cryptography. --no-config: the version floors in pyproject.toml are for development, and hash mode refuses them.
FROM alpine:3.23 AS deps
RUN apk add --no-cache python3 uv
COPY pyproject.toml uv.lock /src/
WORKDIR /src
RUN uv export --frozen --no-dev --no-emit-project -o requirements.txt \
    && uv pip install --no-config --python /usr/bin/python3 --require-hashes --target /deps -r requirements.txt

FROM alpine:3.23
# upgrade: the base image can be older than the security fixes in Alpine's repository.
RUN apk upgrade --no-cache && apk add --no-cache openssl python3
COPY --from=deps /deps /app
COPY axirunners_exporter /app/axirunners_exporter
WORKDIR /app
ENV LISTEN_ADDRESS=0.0.0.0 PYTHONDONTWRITEBYTECODE=1
USER nobody
EXPOSE 9504
ENTRYPOINT ["python3", "-m", "axirunners_exporter"]

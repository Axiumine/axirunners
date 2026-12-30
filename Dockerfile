# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Giovanni Manzoni
FROM alpine:3.23
RUN apk add --no-cache openssl python3 py3-prometheus-client
COPY axirunners_exporter /app/axirunners_exporter
WORKDIR /app
ENV LISTEN_ADDRESS=0.0.0.0 PYTHONDONTWRITEBYTECODE=1
USER nobody
EXPOSE 9504
ENTRYPOINT ["python3", "-m", "axirunners_exporter"]

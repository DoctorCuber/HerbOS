FROM python:3.13-slim

WORKDIR /srv/herbos-ota
RUN apt-get update && apt-get install -y --no-install-recommends openssl curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY cli ./cli
RUN useradd --system --home-dir /data --shell /usr/sbin/nologin herbosota \
    && mkdir -p /data/releases \
    && chown -R herbosota:herbosota /data /srv/herbos-ota \
    && ln -sf /srv/herbos-ota/cli/herbos_ota_cli.py /usr/local/bin/herbos-ota

USER herbosota
ENV HERBOS_OTA_DATA_DIR=/data
ENV HERBOS_OTA_PUBLIC_URL=http://127.0.0.1:8765
EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD curl -sf http://127.0.0.1:8765/api/v1/ota/health || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765", "--proxy-headers", "--forwarded-allow-ips=*"]

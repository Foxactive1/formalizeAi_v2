FROM python:3.11-slim

# Dependências de sistema do WeasyPrint (geração de PDF)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libharfbuzz0b \
        libffi-dev \
        shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONUNBUFFERED=1

# Porta do ambiente: o Render injeta PORT (padrão 10000) e espera o
# serviço escutando nela; local/compose sem PORT continua na 5000.
# 1 worker com threads: o plano free do Render tem 512 MB de RAM e o
# WeasyPrint é pesado — 2 workers disputariam memória. As threads
# mantêm health/página respondendo durante uma geração longa.
# Timeout de 300s: o padrão do gunicorn (30s) mataria o worker no meio
# do pipeline (até 3 ciclos de geração + revisão crítica).
CMD exec gunicorn --workers 1 --threads 4 --timeout 300 \
        --bind "0.0.0.0:${PORT:-5000}" "app:create_app()"

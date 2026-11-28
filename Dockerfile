FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SESSION_COOKIE_SECURE=true \
    TRUST_PROXY=true

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Run as an unprivileged user; the SQLite volume is mounted on instance/.
RUN useradd --create-home --uid 10001 cashflow \
    && mkdir -p /app/cashflow_game/instance \
    && chown -R cashflow:cashflow /app/cashflow_game/instance

WORKDIR /app/cashflow_game
USER cashflow

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"

CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "2", \
     "--timeout", "120", "--forwarded-allow-ips", "*", \
     "--access-logfile", "-", "--error-logfile", "-", "wsgi:app"]

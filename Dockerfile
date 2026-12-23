# SmartDoc AI container image.
# NOTE: written for the portfolio but not yet built or tested (no Docker on the dev machine).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SMARTDOC_ENVIRONMENT=production \
    SMARTDOC_DATA_DIR=/data

WORKDIR /build
COPY pyproject.toml README.md ./
COPY app ./app
COPY migrations ./migrations
RUN pip install . && rm -rf /build

RUN useradd --create-home --uid 10001 smartdoc \
    && mkdir -p /data && chown smartdoc:smartdoc /data
USER smartdoc
WORKDIR /home/smartdoc
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]

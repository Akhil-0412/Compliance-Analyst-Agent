# Backend image — also the Hugging Face Space definition (sdk: docker, port 7860).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=7860

# Hugging Face Spaces run containers as uid 1000.
RUN useradd -m -u 1000 user && mkdir -p /home/user/app/data/cache && chown -R user:user /home/user/app
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --user --upgrade pip && pip install --user -r requirements.txt

COPY --chown=user app ./app
COPY --chown=user data/corpus ./data/corpus
COPY --chown=user scripts ./scripts

# Bake the embedding model and corpus vectors into the image: no download at start-up.
RUN python -m scripts.warmup

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/health',timeout=4)"
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]

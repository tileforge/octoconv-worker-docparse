FROM python:3.12-slim-trixie AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr-eng tesseract-ocr-rus tesseract-ocr libgomp1 libglib2.0-0t64 libgl1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN --mount=type=cache,target=/root/.cache/pip pip install --retries 6 --timeout 150 --index-url https://download.pytorch.org/whl/cpu torch==2.16.0 torchvision==0.29.2
COPY requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip pip install --retries 6 --timeout 150 -r requirements.txt && pip check

FROM python:3.12-slim-trixie AS weights
WORKDIR /app
COPY models/ models/
COPY fetch_models.py .
RUN python fetch_models.py --fetch

FROM runtime
RUN apt-get update && apt-get install -y --no-install-recommends libseccomp2 && rm -rf /var/lib/apt/lists/*
COPY --from=weights /opt/models /opt/models
COPY fetch_models.py .
COPY models/ models/
COPY schema/ schema/
COPY src/ src/
ENV PYTHONPATH=/app/src HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HOME=/tmp
USER nobody
ENTRYPOINT ["python", "-m", "octoconv_worker_docparse"]

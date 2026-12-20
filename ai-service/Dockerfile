FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --timeout 120 --index-url https://download.pytorch.org/whl/cpu torch==2.9.1+cpu && \
    pip install --timeout 120 -r requirements.txt 'sentence-transformers==5.7.0' 'transformers==4.57.6'
COPY fetch_models.py .
RUN python fetch_models.py
COPY vision_weights.py .
RUN python vision_weights.py
COPY requirements-features.txt .
RUN pip install --no-cache-dir -r requirements-features.txt
ENV HF_HUB_OFFLINE=1 MODEL_DIR=/models
COPY . .
RUN mkdir -p /app/.local && chown 10001 /app/.local
USER 10001
CMD ["python", "bootstrap.py"]

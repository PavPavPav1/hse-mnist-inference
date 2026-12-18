FROM python:3.12-slim
ARG MODEL_VERSION=1
ENV PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MODEL_VERSION=${MODEL_VERSION}
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py feature_db.py download_model.py MODEL-LICENSE mnist-8.onnx ./
USER 65532:65532
EXPOSE 8080
CMD ["uvicorn","server:app","--host","0.0.0.0","--port","8080","--workers","1","--no-access-log","--limit-concurrency","64"]

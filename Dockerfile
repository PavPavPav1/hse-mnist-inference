FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /app
RUN pip install --no-cache-dir onnx==1.17.0 uvicorn==0.34.3
COPY server.py MODEL-LICENSE mnist-8.onnx ./
USER 65532:65532
EXPOSE 8080
CMD ["uvicorn","server:app","--host","0.0.0.0","--port","8080","--workers","4","--no-access-log"]

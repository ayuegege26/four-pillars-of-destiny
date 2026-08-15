FROM python:3.12-slim
ARG PIP_INDEX_URL=https://pypi.org/simple
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_INDEX_URL=${PIP_INDEX_URL} \
    GUANXIANG_DB=/app/data/observatory.db
WORKDIR /app

COPY api/requirements.txt /app/api/requirements.txt
RUN pip install --no-cache-dir -r /app/api/requirements.txt
COPY api /app/api
COPY data/raw /app/data/raw
COPY scripts /app/scripts
COPY web/dist /app/web/dist

# Keep the database and runtime-generated files outside the image. The initial
# database is created by the documented deployment bootstrap before serving.
VOLUME ["/app/data"]
EXPOSE 8780
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8780/api/health', timeout=3).read()"
CMD ["uvicorn", "api.app:app", "--host", "0.0.0.0", "--port", "8780"]

FROM node:22.14-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home appuser
COPY app.py ./
COPY src/ ./src/
COPY --from=frontend /build/dist ./frontend/dist/
RUN mkdir -p /data && chown appuser:appuser /data
USER appuser
ENV HOST=0.0.0.0 PORT=8000 INDOINVEST_DEMO=1 INDOINVEST_NETWORK=0 INDOINVEST_ALLOW_REFRESH=0 INDOINVEST_DB_PATH=/data/indoinvest.db
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3)"
CMD ["python", "app.py"]

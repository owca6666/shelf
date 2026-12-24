# --- 1. build the web interface ---
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json ./
RUN npm install --no-audit --no-fund
COPY web/ ./
RUN npm run build

# --- 2. install Python packages ---
FROM python:3.13-slim AS deps
COPY requirements.txt .
RUN pip install --no-cache-dir --no-compile --target=/deps -r requirements.txt

# --- 3. runtime ---
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/deps \
    DATA_DIR=/app/data WEB_DIR=/app/web PUID=1000 PGID=1000
WORKDIR /app
COPY --from=deps /deps /deps
COPY --from=web /web/dist ./web
COPY app ./app
COPY entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh && mkdir -p /app/data && chown 1000:1000 /app/data
VOLUME /app/data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
ENTRYPOINT ["/entrypoint.sh"]
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM node:20-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/rankenberry-frontent/package*.json ./
RUN npm ci
COPY frontend/rankenberry-frontent/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=5001
WORKDIR /app/backend
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /build/frontend/dist /app/frontend/rankenberry-frontent/dist
RUN mkdir -p /data
EXPOSE 5001
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port ${PORT} --workers 1"]

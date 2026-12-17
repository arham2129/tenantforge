FROM node:24-bookworm-slim AS ui
WORKDIR /web
COPY package*.json ./
RUN npm ci --ignore-scripts
COPY src src
COPY public public
COPY tsconfig.json vite.config.js index.html ./
RUN npm run build
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 tenant && mkdir .local && chown tenant .local
COPY alembic.ini ./
COPY app app
COPY migrations migrations
COPY --from=ui /web/dist dist
USER tenant
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]

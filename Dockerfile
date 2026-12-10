# --- 1. Build the React app ---
FROM node:22-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- 2. Django API + static serving of the built app ---
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_DEBUG=false \
    PORT=8000
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=frontend /app/frontend/dist frontend/dist
RUN python backend/manage.py collectstatic --noinput
EXPOSE 8000
# Threads let one worker overlap the (I/O-bound) routing and weather calls.
CMD gunicorn config.wsgi --chdir backend --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120

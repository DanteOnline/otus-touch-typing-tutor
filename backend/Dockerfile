FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .
COPY alphabet/ /app/alphabet/

ENV ALPHABET_PATH=/app/alphabet/main.txt

RUN DJANGO_SECRET_KEY=docker-build-only-secret \
    INTERNAL_API_SECRET=docker-build-only-internal \
    python manage.py migrate --noinput

# Port 8000 is for the internal Docker network only; do not publish it on the host.
EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
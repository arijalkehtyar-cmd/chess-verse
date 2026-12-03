FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --create-home arena
COPY . .
RUN mkdir -p instance && chown arena instance
USER arena
EXPOSE 8000
CMD ["gunicorn","--workers","1","--threads","32","--bind","0.0.0.0:8000","wsgi:app"]

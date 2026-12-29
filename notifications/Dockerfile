FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 5000
CMD ["sh", "-c", "python -c 'from app import create_app; create_app()' && gunicorn --bind 0.0.0.0:5000 --workers 2 'app:create_app()'"]
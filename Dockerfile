FROM python:3.11-slim
WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt
COPY . /app
WORKDIR /app/backend
RUN python -c "from app import init_db; init_db()"
EXPOSE 8000
CMD ["python", "app.py"]

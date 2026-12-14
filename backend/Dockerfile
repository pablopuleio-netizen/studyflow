FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY config ./config
COPY alembic.ini .
COPY alembic ./alembic
COPY alembic_alpha.ini .
COPY alembic_alpha ./alembic_alpha
COPY docker ./docker
COPY scripts ./scripts
COPY tests ./tests
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]


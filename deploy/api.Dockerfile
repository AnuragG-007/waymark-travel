FROM python:3.12-slim
WORKDIR /srv/waymark
COPY backend/pyproject.toml backend/
COPY backend/app backend/app
COPY backend/migrations backend/migrations
RUN pip install --no-cache-dir -e 'backend[workflow]' \
    && useradd --system --create-home waymark
USER waymark
ENV PYTHONUNBUFFERED=1 LANGGRAPH_STRICT_MSGPACK=true
CMD ["python", "-m", "uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM python:3.12-slim-bookworm
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends fonts-noto-core libgomp1 libfribidi0 \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml .
COPY app app
RUN pip install --no-cache-dir . && python -c "from PIL import features; assert features.check('raqm')"
COPY alembic.ini .
COPY alembic alembic
COPY scripts/bootstrap_admin.py scripts/__init__.py scripts/
USER 10001
CMD ["sh", "-ec", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --forwarded-allow-ips='*'"]

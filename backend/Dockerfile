FROM python:3.12-slim-bookworm
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TORCH_HOME=/opt/torch OMP_NUM_THREADS=2
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
# CPU wheels keep the single-server image free of CUDA libraries.
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu \
    torch==2.10.0+cpu torchvision==0.25.0+cpu
RUN python -c "from torchvision.models import MobileNet_V3_Small_Weights as W; W.IMAGENET1K_V1.get_state_dict(progress=False, check_hash=True)"
COPY pyproject.toml .
COPY app app
RUN pip install --no-cache-dir . && pip check
COPY scripts/__init__.py scripts/bootstrap_admin.py scripts/
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin fasal
USER fasal
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--forwarded-allow-ips=*"]

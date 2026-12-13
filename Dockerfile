FROM python:3.12-slim

ARG INSTALL_YOLO=false

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-cpu.txt ./requirements-cpu.txt
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements-cpu.txt

# The default container matches the Windows demo and uses SYNTHETIC_FALLBACK.
# Set INSTALL_YOLO=true at build time to include CPU PyTorch and YOLOv8.
RUN if [ "$INSTALL_YOLO" = "true" ]; then \
      python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.7.1+cpu torchvision==0.22.1+cpu \
      && python -m pip install "ultralytics>=8.3,<9" opencv-python-headless==4.11.0.86 "Pillow>=10.0" "numpy>=1.26"; \
    fi

COPY . /app

RUN mkdir -p /app/storage/incidents /app/storage/failure_witness /app/data_lakehouse

RUN if [ "$INSTALL_YOLO" = "true" ]; then \
      python -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"; \
    fi

EXPOSE 8000 8501

CMD ["python", "worker.py"]

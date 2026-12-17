FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY . .

RUN cmake -S cpp_engine -B cpp_engine/build \
    -DASB_BUILD_TESTS=OFF \
    -DASB_OPT_LEVEL=O2 \
    -DCMAKE_BUILD_TYPE=Release \
    && cmake --build cpp_engine/build --config Release --parallel 2

EXPOSE 10000

CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]

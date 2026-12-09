FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY agent/requirements.txt /app/edge/agent/requirements.txt
RUN pip install --no-cache-dir -r /app/edge/agent/requirements.txt

COPY agent /app/edge/agent
ENV PYTHONPATH=/app

CMD ["python", "-m", "edge.agent.worker"]

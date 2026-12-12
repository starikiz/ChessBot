FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
# Sunucu ici Stockfish (dis motor servisleri cevap vermezse kullanilir)
RUN apt-get update \
    && apt-get install -y --no-install-recommends stockfish \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ghbot ./ghbot
COPY main.py .
EXPOSE 8080
CMD ["python", "main.py"]

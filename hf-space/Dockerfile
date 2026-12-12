FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Resmi Stockfish 17.1: hizli (AVX2) ve uyumlu (SSE4.1) surumler; calisan secilir
WORKDIR /opt/stockfish
RUN for v in avx2 sse41-popcnt; do \
      curl -fsSL -o sf.tar "https://github.com/official-stockfish/Stockfish/releases/download/sf_17.1/stockfish-ubuntu-x86-64-$v.tar" \
      && tar -xf sf.tar && mv "stockfish/stockfish-ubuntu-x86-64-$v" "/opt/stockfish/sf-$v" \
      && rm -rf sf.tar stockfish; \
    done && chmod +x /opt/stockfish/sf-*

RUN pip install --no-cache-dir "chess>=1.10" \
    && pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch==2.8.0" \
    && pip install --no-cache-dir "maia2==0.11.0"

# Maia-2 modelleri (blitz + rapid) kurulumda indirilir
RUN python -c "from maia2 import model; [model.from_pretrained(type=k, device='cpu', save_root='/opt/maia2') for k in ('blitz', 'rapid')]" \
    && chmod -R a+rX /opt/maia2

# Hugging Face Docker Space'leri 1000 numarali kullaniciyla calistirir
RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user/app
COPY --chown=user app.py maia.py hybrid.py ./

EXPOSE 7860
CMD ["python", "app.py"]

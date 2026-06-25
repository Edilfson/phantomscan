# PhantomScan — 7/24 paper-trading bot konteyneri
# Oracle Cloud / herhangi bir Linux VM veya container host'unda çalışır.
FROM python:3.12-slim

WORKDIR /app

# Bağımlılıkları önce kur (katman cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Uygulama
COPY . .

# Kalıcı veri (SQLite + log) için volume — host'a bağlanmalı ki restart'ta kaybolmasın
VOLUME ["/app/data"]

ENV PYTHONUTF8=1 \
    PYTHONUNBUFFERED=1

# 7/24 botları çalıştır
CMD ["python", "-m", "src.runner"]

# 約束事 5章：待ち受けポートは app-hosting-kit が設定する PORT で受け取る（未設定時は 8000）。
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# 一般ユーザーで動かす（root で動かさない）
RUN useradd --create-home --uid 10001 appuser
USER appuser

ARG APP_VERSION=local
ENV APP_VERSION=${APP_VERSION}
EXPOSE 8000

# sh -c にして ${PORT} を読めるようにする。exec で uvicorn を1番の処理にして、停止の合図を受け取れるようにする。
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'"]

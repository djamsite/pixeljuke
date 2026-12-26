FROM python:3.13-alpine
RUN adduser -D -u 1000 pixeljuke && mkdir /data /music /games && chown pixeljuke /data
WORKDIR /app
COPY pixeljuke pixeljuke
COPY web web
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIXELJUKE_HOST=0.0.0.0 PIXELJUKE_DATA=/data PIXELJUKE_MUSIC=/music PIXELJUKE_GAMES=/games
USER pixeljuke
VOLUME /data
EXPOSE 8130
HEALTHCHECK --interval=60s --timeout=5s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8130/healthz', timeout=4)"]
ENTRYPOINT ["python", "-m", "pixeljuke"]

#!/bin/sh
# web: siteyi açar, worker: arka plan işlerini çalıştırır,
# healthcheck: site ayakta mı diye bakar (imajda curl yok), diğerleri: verilen komut
set -e

case "$1" in
  web)
    python manage.py migrate --noinput
    exec gunicorn config.wsgi --bind "0.0.0.0:${PORT:-8000}" --workers "${WEB_CONCURRENCY:-2}" --access-logfile - --no-control-socket
    ;;
  worker)
    # Tabloları web'deki migrate açar. Worker ondan önce açılırsa burada bekler
    trap 'exit 0' TERM INT # beklerken de hemen durdurulabilsin
    until python manage.py migrate --check >/dev/null & wait $!; do
      echo "Worker bekliyor: migrate henüz bitmedi ya da veritabanına ulaşılamıyor"
      sleep 5 & wait $!
    done
    exec python manage.py procrastinate worker
    ;;
  healthcheck)
    exec python -c "from urllib.request import urlopen; urlopen('http://localhost:${PORT:-8000}/healthz/', timeout=4)"
    ;;
  *)
    exec "$@"
    ;;
esac

FROM python:3.15-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod

WORKDIR /app

COPY backend/requirements/ requirements/
RUN pip install --no-cache-dir -r requirements/prod.txt

COPY docker/entrypoint.sh /entrypoint.sh
COPY backend/ .
# Bu değerler yalnızca CSS ve statik dosyalar içindir, imajda kalmaz
RUN chmod +x /entrypoint.sh \
    && export SECRET_KEY=build ALLOWED_HOSTS=build DATABASE_URL=postgres://build/build \
    && python manage.py tailwind build \
    && python manage.py collectstatic --noinput \
    && rm -rf .django_tailwind_cli \
    && useradd --no-create-home app

USER app
EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
CMD ["web"]

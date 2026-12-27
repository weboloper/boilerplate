# Shared hosting'de yayına alma

cPanel gibi, Python uygulamasını `passenger_wsgi.py` ile açan hosting'ler için. Panel adları hosting'e göre değişebilir.

## Başlamadan önce

Hosting'de şunlar yoksa bu proje orada çalışmaz:

- **Python 3.12 veya üstü** (Django 6.1 bunu ister, proje 3.15 ile geliştirildi)
- **PostgreSQL.** Küçük bir projede SQLite da olur, o zaman veritabanı ve cron adımlarını atla.
- **Terminal veya SSH**
- **SSL sertifikası.** Canlı ayar her isteği `https` adresine yönlendirir.

## Dev mi, prod mu?

Canlıda her zaman **prod**. İki ayrı yerde seçilir:

| Yer | Varsayılan | Ne yapmalı |
| --- | --- | --- |
| Site (`passenger_wsgi.py`) | prod | `config.settings.prod` satırı kalsın |
| Terminaldeki `manage.py` | **dev** | Önce aşağıdaki `export` komutunu çalıştır |

`DEBUG` için bir şey yazma, prod'da zaten kapalıdır. `.env` dosyasına `DEBUG=...` yazmanın etkisi yoktur.

## Static dosyaları

| Yer | Ne | GitHub'a gider mi? |
| --- | --- | --- |
| `backend/static/` | Kaynak dosyalar (JS vb.) | Evet |
| `backend/static/css/tailwind.css` | Tailwind'in ürettiği CSS | Hayır |
| `backend/staticfiles/` | `collectstatic` çıktısı | Hayır |

`collectstatic` GitHub'a göndermeden önce değil, **sunucuda, her yayında** çalışır. `.gitignore` buna engel değildir: komut `static/` klasörünü okur, `staticfiles/` klasörünü sunucuda kendisi oluşturur.

`tailwind.css` GitHub'dan gelmediği için onu bilgisayarında üretip elle yüklersin.

## İlk kurulum

1. Kodu hosting'e al. Proje klasörü `public_html` dışında olsun, yoksa `.env` internetten açılabilir.
2. Panelden Python uygulamasını oluştur. Uygulama klasörü `passenger_wsgi.py` dosyasının olduğu klasördür. Panel bu dosyayı kendi örneğiyle değiştirirse projedekini geri koy.
3. PostgreSQL veritabanı ve kullanıcısı oluştur. SQLite kullanacaksan 4. adımda `DATABASE_URL=sqlite:///db.sqlite3` yaz.
4. `passenger_wsgi.py` ile aynı klasöre `.env` dosyası koy:

   ```
   SITE_NAME=Site adı
   SECRET_KEY=uzun-rastgele-bir-deger
   DATABASE_URL=postgres://kullanici:sifre@localhost:5432/veritabani
   ALLOWED_HOSTS=ornek.com,www.ornek.com
   DEFAULT_FROM_EMAIL=bilgi@ornek.com
   EMAIL_HOST=mail.ornek.com
   EMAIL_PORT=587
   EMAIL_HOST_USER=bilgi@ornek.com
   EMAIL_HOST_PASSWORD=sifre
   ```

   `ALLOWED_HOSTS` içine `https://` yazma. Bilgisayarındaki `SECRET_KEY` değerini kullanma.

5. Aşağıdaki "Her yayında" adımlarını uygula.
6. Aynı terminalde yönetici hesabını aç: `python manage.py createsuperuser`

## Her yayında

**1. Bilgisayarında**, `backend` içinde CSS'i üret:

```powershell
python manage.py tailwind build
```

**2.** Yeni kodu hosting'e al, sonra `backend/static/css/tailwind.css` dosyasını hosting'de aynı yere yükle.

**3. Hosting terminalinde** panelin verdiği komutla sanal ortamı aç, proje klasörüne gir ve sırayla çalıştır:

```bash
export DJANGO_SETTINGS_MODULE=config.settings.prod
cd backend
pip install -r requirements/prod.txt
python manage.py migrate
python manage.py collectstatic --noinput
```

`export` yalnızca o terminal açıkken geçerlidir, her seferinde yeniden yaz.

**4.** Uygulamayı panelden yeniden başlat.

> Paketler için `requirements/prod.txt` kullan. `backend/requirements.txt` içinde prod'un istediği `whitenoise` yok, onunla kurarsan site prod ile açılmaz.

## Kayıt ve şifre e-postaları

SQLite'ta e-postayı site hemen kendisi gönderir, bu bölümü atla. PostgreSQL'de bu e-postaları site değil, ayrı çalışan **worker** gönderir. Shared hosting'de sürekli açık worker genelde çalışmaz. Yerine panelden dakikada bir çalışan bir cron işi dene. Komut bekleyen işleri bitirip kapanır:

```bash
cd /home/KULLANICI/PROJE/backend && /SANAL_ORTAM/bin/python manage.py procrastinate worker --one-shot --settings=config.settings.prod
```

Hosting buna izin vermiyorsa e-postalar sırada bekler, gitmez. O zaman `.env` dosyasına `USE_DB_TASKS=False` yaz: cron gerekmez, e-postayı site hemen kendisi gönderir.

## Açılmazsa

| Belirti | Olası sebep |
| --- | --- |
| Günlükte `No module named 'whitenoise'` | `requirements/prod.txt` kurulmamış |
| 500, günlükte `Missing staticfiles manifest entry` | `collectstatic` çalışmamış, dev ile çalışmış ya da `tailwind.css` yüklenmemiş |
| 400 Bad Request | Alan adı `ALLOWED_HOSTS` içinde yok |
| Sürekli yönlendirme | SSL kurulu değil ya da hosting `https` bilgisini uygulamaya iletmiyor |
| Kod değişti, site aynı | Uygulama yeniden başlatılmamış |

Gerçek hata hosting'in hata günlüğünde yazar. Sebebi bulmak için canlıda `DEBUG=True` yapma, kodunu ve ayarlarını ziyaretçiye gösterir.

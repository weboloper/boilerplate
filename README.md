# Boilerplate

Yeni projeler için sade Django temeli: e-posta ile giriş, organizasyonlar (multi-tenant), denetim kaydı, Django admin ve Procrastinate ile arka plan işleri. SaaS'ta PostgreSQL, küçük işlerde SQLite ile çalışır.

## İlk kurulum

Gerekenler: Python 3.15 ve Docker Desktop. Küçük bir projeyse Docker gerekmez, [SQLite ile küçük proje](#sqlite-ile-küçük-proje) bölümüne bak.

```powershell
py -m venv env
env\Scripts\activate
pip install -r backend/requirements/dev.txt
copy .env.example .env
docker compose up -d --wait
cd backend
python manage.py migrate
python manage.py createsuperuser
```

`.env` zaten varsa `copy` satırını atla. Her commit öncesi otomatik kontrol istersen bir kez `pre-commit install` çalıştır.

## Her gün

```powershell
docker compose up -d
env\Scripts\activate
cd backend
python manage.py tailwind runserver
```

Bu komut siteyi açar ve HTML'de yazdığın Tailwind sınıflarını kaydettikçe CSS'e çevirir. İlk çalıştırmada Tailwind'i indirir (yaklaşık 110 MB), Node.js gerekmez.

Site http://localhost:8000, yönetim http://localhost:8000/admin/ adresinde açılır.

Arka plan işleri için kökte ikinci bir terminal aç (SQLite'ta gerekmez):

```powershell
env\Scripts\activate
cd backend
python manage.py procrastinate worker
```

Kayıt ve şifre sıfırlama e-postalarını bu komut gönderir, yerelde o terminale yazar. Çalışmıyorsa e-postalar sırada bekler.

## SQLite ile küçük proje

`.env` dosyasında `DATABASE_URL=sqlite:///db.sqlite3` yaz, `docker compose` komutlarını atla, gerisi aynı. Worker açılmaz: arka plan işi çağrıldığı anda çalışır, e-posta sitenin terminaline yazılır. İş hata verirse sayfa çökmez, hata terminale yazılır.

Kod değişikliği gerekmez, seçimi `DATABASE_URL` yapar. PostgreSQL'de de worker istemezsen `.env` dosyasına `USE_DB_TASKS=False` yaz: iş o anda çalışır, e-posta gidene kadar sayfa bekler.

## Arka plan işleri

Yeni iş, modülün `tasks.py` dosyasına yazılır ve her zaman `apps.core.jobs` içindeki `app` kullanılır:

```python
from apps.core.jobs import app


@app.task(retry=3)
def send_receipt(order_id):
    ...
```

Çağırırken `send_receipt.defer(order_id=5)` yaz. Kayıt nesnesi değil `id` gibi basit değerler ver.

- **İleri tarihli:** `send_receipt.configure(schedule_in={"hours": 1}).defer(order_id=5)`
- **Her gece 3'te:** `@app.task` satırının üstüne `@app.periodic(cron="0 3 * * *", tzinfo="Europe/Istanbul")` ekle. İş `timestamp` adında bir değer alır.
- **Aynı anda kaç iş:** `.env` içinde `WORKER_CONCURRENCY`, varsayılan 3.

### Neyi seçtik, neyi yapmaz

PostgreSQL'de Procrastinate'i seçtik, çünkü tekrar deneme, ileri tarihli ve zamanlanmış işler hazır geliyor, Redis de gerekmiyor. SQLite'ta çalışmadığı için orada yüklenmez, `apps/core/jobs.py` aynı yazımla işi o anda çalıştırır.

- **Worker'sız çalışırken** tekrar deneme yoktur. İleri tarihli iş çalışmaz ve loga uyarı yazılır, zamanlanmış iş kendiliğinden başlamaz.
- **Yarıda kalan iş kurtarılmaz.** Worker iş ortasında zorla kapanırsa (elektrik, bellek, çökme) iş admin'de "doing" görünür, yeniden denenmez. Canlıda normal kapatmada worker elindeki işi bitirir. Önemli işi, yeniden çalışınca zarar vermeyecek şekilde yaz.
- **Bakma aralığı:** Yeni iş hemen başlar. Tekrar denenecek ve ileri tarihli işler ise worker'ın kuyruğa bir sonraki bakışında başlar. Aralık `.env` içinde `WORKER_POLL_INTERVAL`, varsayılan 5 saniye. 300 yaparsan bu işler 5 dakikaya kadar gecikebilir.
- **Sorgu başına ücretli veritabanı** (Prisma Postgres gibi): `WORKER_POLL_INTERVAL=300` boştaki sorguları çok azaltır, sıfırlamaz. Worker bağlantıyı canlı tutmak için 30 saniyede bir küçük bir sorgu daha atar, bunun ayarı yok.

## Organizasyonlar (multi-tenant)

Her müşteri bir **organizasyon**. Hepsi aynı veritabanındadır, her kayıt hangi organizasyona ait olduğunu bilir. Bir kişi birden fazla organizasyonda olabilir, menüden seçer, son seçimi hatırlanır.

`.env` içinde:

- `MULTI_TENANT=True` (varsayılan): kayıt olan kendi organizasyonunu açar, üye davet eder. Ayarı canlıda unutursan müşteriler birbirinin verisini görmesin diye varsayılan budur.
- `MULTI_TENANT=False`: tek organizasyon kendiliğinden açılır, **kayıt olan herkes ona katılır**, organizasyon ekranları görünmez. Kod aynı kalır.

Seçimi ilk `migrate`'ten önce yap. `False` ile başlayıp sonra `True` yapabilirsin. Tersi yalnızca tek organizasyon varken olur, yoksa site hata verip durur, yönetim paneli açık kalır.

| Rol | Ne yapar |
| --- | --- |
| Sahip | Herkesi yönetir, her rolü verebilir. En az bir sahip kalır |
| Yönetici | Yalnızca üye davet eder ve çıkarır |
| Üye | Üye listesini görür |

### Organizasyona ait tablo

`TenantModel`'den türet, gerisi hazır gelir:

```python
from apps.tenants.base import TenantModel


class Customer(TenantModel):
    name = models.CharField(max_length=200)
```

- `Customer.objects` yalnızca geçerli organizasyonu görür. Yeni kayda organizasyonu kendisi yazar.
- Organizasyon belli değilse sorgu her şeyi döndürmez, `TenantRequired` hatası verir.
- **Sayfa:** `@login_required` yerine `@tenant_required`. Kişinin rolü `request.membership.role` içindedir.
- **API:** `APIView` yerine `TenantAPIView`.
- **Yönetim paneli:** `ModelAdmin` yerine `TenantAdmin`, bütün organizasyonları gösterir.
- **Komut ya da shell:** `with TenantContext.use(organization):` içinde çalış.
- **Aynı ad iki kez olmasın:** `UniqueConstraint(fields=["organization", "name"], name="...")`

**Kendiliğinden süzülmeyenler:** `all_objects`, `raw()` ile yazılan SQL ve başka tablodan geçen sorgular (`User.objects.filter(notes__title=...)` gibi). Formdan gelen id'yi doğrudan `branch_id=...` diye kaydetme, önce `Branch.objects.get(pk=...)` ile al. Yedek için `dumpdata` kullanırsan `--all` ekle.

### Organizasyona ait arka plan işi

Worker hangi sayfadan çağrıldığını bilmez, organizasyonu iş kendisi taşır:

```python
from apps.core.jobs import app
from apps.tenants.jobs import tenant_task


@app.task(retry=3)
@tenant_task
def send_report(note_id):
    ...


send_report.defer(organization_id=request.membership.organization_id, note_id=5)
```

Zamanlanmış iş her organizasyon için çalışacaksa `Organization.objects.all()` üzerinde dönüp her biri için `defer` çağır.

"Hangi organizasyon?" sorusunun cevabı tek yerdedir: `apps/tenants/resolver.py`. Alt alan adı (`berber.site.com`) istersen ağırlıkla orası değişir. İki sekmede iki ayrı organizasyon açılamaz, son seçilen geçerlidir.

## Denetim kaydı (audit)

"Bunu kim değiştirdi, kim sildi?" sorusunun cevabı yönetim panelindeki **Denetim** bölümündedir. Yalnızca okunur, panelden kimse ekleyemez, değiştiremez, silemez.

Her kayıtta kişi, zaman, organizasyon, işlem, kayıt ve değişen alanların eski ve yeni değeri vardır. Adlar o günkü haliyle yazılır, kişi ya da organizasyon silinse de geçmiş okunur. Bu yüzden silinen kişinin e-postası da burada kalır.

| Tablo | Ne tutulur |
| --- | --- |
| Organizasyon, üyelik (rol), davet | Ekleme, değiştirme, silme |
| Kullanıcı, not | Yalnızca silme |

### Yeni modülde kullanma

Modelin üstüne `@audited` yaz, `migrate` gerekmez:

```python
from apps.audit.decorators import audited


@audited(hide=["iban"])
class Customer(TenantModel):
    ...
```

- `@audited`: ekleme, değiştirme ve silme. `@audited(deletes_only=True)`: yalnızca silme.
- **Gizli değerler:** Adında `password`, `secret`, `token`, `hash`, `api_key`, `sifre` ya da `parola` geçen alanın değeri yazılmaz, "(gizli)" görünür. Diğer gizli alanları `hide` ile sen söyle. Modelin `__str__` metni de kayda girer, içine gizli değer koyma.
- **Kişi:** Sayfa, API ve yönetim panelinde giriş yapan kişidir. Komut, shell ve arka plan işinde "Sistem" yazılır. İşi bir kişi adına yapıyorsan id'sini işe ver ve kodu `with acting_as(user):` içine al (`apps.audit.context`).

### Kaydedilmeyenler

Kayıt, Django'nun `save()` ve `delete()` çağrılarında yazılır. Şunlar **yakalanmaz**:

- `QuerySet.update()`, `bulk_create()`, `bulk_update()`, `raw()` ve elle yazılan SQL. Önemli değişiklikte kayıtları tek tek `save()` et. `QuerySet.delete()` ve silinenle birlikte giden bağlı kayıtlar yakalanır.
- `ManyToManyField` ekleme ve çıkarmaları (kullanıcının grupları ve izinleri gibi).
- Bağlı kayıt silinince `SET_NULL` ile boşalan alanlar.
- `loaddata` ve migration içindeki değişiklikler.

Ekleme ve değiştirmede kayıt, `save()` bittikten hemen sonra yazılır. İkisi ya birlikte olsun ya hiç olmasın istiyorsan `transaction.atomic()` içinde çalış.

Hazır paket (django-auditlog) yerine küçük kendi kodumuzu seçtik: paket Django 6.1'i destekliyor ama organizasyonu bilmiyor, onu yine biz ekleyecektik.

## Klasörler

| Yer | İçinde ne var |
| --- | --- |
| `backend/config` | Ayarlar (`base` ortak, `dev` bilgisayarın, `prod` canlı) ve adresler |
| `backend/apps` | Modüller. `core` ortak kodlar, `accounts` kullanıcı, giriş ve şifre, `tenants` organizasyon, üyelik ve davet, `audit` denetim kaydı, `notes` örnek modül |
| `backend/templates` | Ortak HTML: sayfa düzenleri, menü, form ve sayfalama parçaları |
| `backend/styles` | `app.css`: marka rengi, düğme, kutu ve form görünümü |
| `backend/static` | JS dosyaları (HTMX ve Alpine `vendor` içinde) ve üretilen CSS |
| `backend/requirements` | Paketler (`base`, `dev`, `prod`) |
| `docker` | Yalnızca yayına alma dosyaları |
| `scripts` | Yedek alma ve yeni proje açma |

## Yeni modül

`backend` içindeyken:

```powershell
mkdir apps/urunler
python manage.py startapp urunler apps/urunler
```

`apps/urunler/apps.py` içinde `name = "apps.urunler"` yap ve `INSTALLED_APPS` listesine `"apps.urunler"` ekle. Arka plan işleri için [Arka plan işleri](#arka-plan-işleri) bölümüne bak.

## Arayüz

- Giriş yapmış kişinin sayfaları `base_app.html` (menülü), yapmamış kişininkiler `base_auth.html` (ortada tek kutu) dosyasından türer.
- Menüye link eklemek için `templates/partials/menu.html`, renkler için `styles/app.css` dosyasını düzenle.
- Form alanları `{% include "partials/form_fields.html" %}`, sayfa düğmeleri `{% include "partials/pagination.html" %}` ile gelir.
- Sayfa yenilenmeden değişen yerlerde HTMX, menü açma gibi küçük hareketlerde Alpine kullanılır. Örneği `apps/notes` içinde.

## Örnek modülü silme

`apps/notes` liste, arama, sayfalama ve form örneğidir. Yeni projede işin bitince `backend` içindeyken:

1. `python manage.py migrate notes zero` çalıştır. Tablosu ve içindeki notlar silinir.
2. `apps/notes` klasörünü sil.
3. `config/settings/base.py`, `config/urls.py` ve `templates/partials/menu.html` içindeki `notes` satırlarını sil.

## View yazım kuralı

- **Sayfalar:** Kendi yazdığımız her view fonksiyondur. Yalnızca Django'nun hazır verdiği hesap sayfaları (giriş, şifre) sınıf olarak kalır.
- **API:** Django REST Framework'ün `APIView` sınıfı, içinde açıkça yazılmış `get`, `post` ve `patch`.
- Sayfa ile API'nin ortak işi modülün `services.py` dosyasına yazılır, iki kez yazılmaz.

## API

Mobil uygulama gibi istemciler için, şimdilik hesap işlemleri ve organizasyon listesi. Hesap kodu `apps/accounts/api` içinde, adresler `/api/v1/accounts/` ile başlar:

| Adres | İş |
| --- | --- |
| `POST signup/` | `email` alır, kayıt linki yollar |
| `POST signup/confirm/` | `token` (linkin son parçası), `password`, isteğe bağlı `first_name`, `last_name` ve `organization_name` alır, hesabı açar, `token` döndürür |
| `POST login/` | `email`, `password` alır, `token` döndürür |
| `POST logout/` | Bu cihazın oturumunu kapatır |
| `GET me/` | Giriş yapan kullanıcı |
| `PATCH me/` | `first_name` ve `last_name` günceller, kullanıcıyı döndürür |
| `POST password-change/` | `old_password`, `new_password` alır, yeni `token` döndürür |
| `POST password-reset/` | `email` alır, sıfırlama linki yollar |
| `POST password-reset/confirm/` | `uid`, `token` (linkin son iki parçası), `new_password` alır |

Giriş isteyen adreslere `Authorization: Bearer <token>` başlığı eklenir. Token 90 gün geçerlidir, şifre değişince hepsi geçersiz olur.

`GET /api/v1/organizations/` kişinin organizasyonlarını (`id`, `name`, `role`) döndürür. `TenantAPIView` adreslerine seçilen organizasyon `X-Organization: <id>` başlığıyla gönderilir. Kişinin tek organizasyonu varsa başlık gerekmez, üye olmadığı organizasyonda 403 döner.

## Komutlar

| İş | Komut |
| --- | --- |
| Testler | `python manage.py test` (`backend` içinde) |
| Giriş kilitlerini açma | `python manage.py axes_reset` (`backend` içinde) |
| Kod kontrolü | `pre-commit run --all-files` |
| Yedek alma (PostgreSQL) | `python scripts/backup_db.py` (kökte) |
| Yeni proje | `python scripts/new_project.py D:\repository\yeni-proje` (kökte) |

İki projeyi aynı anda çalıştıracaksan birinin `.env` dosyasında `DB_PORT` ve `DATABASE_URL` portunu değiştir, örneğin 5433.

## Yayına alma

Shared hosting (cPanel, `passenger_wsgi.py`) kullanıyorsan: [SHARED_HOSTING.md](SHARED_HOSTING.md). Aşağısı Docker içindir.

Bilgisayarında açtığın iki komut canlıda iki ayrı servistir, ikisi de aynı `docker/Dockerfile` dosyasından çıkar:

| Servis | Bilgisayarında | Canlıda |
| --- | --- | --- |
| **web** (site) | `python manage.py tailwind runserver`, sen açarsın | Kendiliğinden açılır, önce `migrate` çalışır. CSS imaj derlenirken üretilir |
| **worker** (e-posta ve arka plan işleri) | `python manage.py procrastinate worker`, sen açarsın | Bir kez tanımlarsın, sonra kendiliğinden açılır: `/entrypoint.sh worker` |

Hangisinin önce açıldığı önemli değildir: worker, web'deki `migrate` bitene kadar bekler ve bunu loga yazar.

Worker'ı tanımlamazsan site normal görünür ama kayıt ve şifre e-postaları gitmez. Hata veren işler admin'deki Procrastinate bölümünde kalır, başarıyla bitenler silinir.

### Coolify

1. Bir PostgreSQL veritabanı aç.
2. **web:** Repodan yeni uygulama aç. Build Pack `Dockerfile`, Base Directory `/`, Dockerfile Location `/docker/Dockerfile`, Ports Exposes `8000`. Alan adını ekle, ortam değişkenlerini gir ve yayınla.
3. **worker:** Aynı repodan, aynı ayarlarla ikinci bir uygulama aç. Alan adı verme. Custom Docker Options alanına şunu yaz: `--entrypoint "/entrypoint.sh worker"`
4. Healthcheck, web için: türü `CMD`, komutu `/entrypoint.sh healthcheck`. Worker'da kapalı kalsın.
5. Yeni kod gönderince ikisi de güncellensin diye otomatik yayını (Auto deploy) iki uygulamada da aç.

### Railway

Aynı repodan iki servis aç, ikisinde de `RAILWAY_DOCKERFILE_PATH=/docker/Dockerfile` olsun. Worker'ın Custom Start Command alanına `/entrypoint.sh worker` yaz. Web'in sağlık kontrolü adresi `/healthz/`.

### Ortam değişkenleri

İki servise de aynıları girilir, açıklamaları `.env.example` içinde:

- **Zorunlu:** `SECRET_KEY`, `DATABASE_URL`, `ALLOWED_HOSTS` (alan adın)
- **E-posta gitmesi için:** `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`
- **İsteğe bağlı:** `SITE_NAME`, hata takibi için `SENTRY_DSN`

# AutoCare – Araç Bakım Takip Sistemi

Araçların teknik bilgilerini, bakım kayıtlarını ve bakım geçmişini yöneten basit bir web uygulaması.

- **Frontend:** React + TypeScript + Vite + Tailwind CSS
- **Backend:** Python FastAPI + SQLAlchemy + Pydantic
- **Veritabanı:** SQLite (`backend/autocare.db`, ilk açılışta otomatik oluşur)

## Çalıştırma

Gereksinimler: Python 3.9+, Node.js 18+

**1. Backend**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API dokümantasyonu: http://localhost:8000/docs

**2. Frontend** (ayrı bir terminalde)

```bash
cd frontend
npm install
npm run dev
```

Uygulama: http://localhost:5173 — `/api` istekleri Vite tarafından backend'e yönlendirilir.

## Yapılandırma ve güvenlik

Ayarlar `backend/app/settings.py` içinde ortam değişkenlerinden okunur; `.env.example` örnek değerleri içerir. `.env` dosyaları `.gitignore` ile takipten çıkarılır (`git check-ignore` ile doğrulandı); `.env.example` takip edilebilir.

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `APP_ENV` | `development` | `production` ise Swagger/ReDoc/OpenAPI kapanır, HSTS eklenir |
| `AUTOCARE_DATABASE_URL` | `sqlite:///./autocare.db` | Veritabanı bağlantı adresi (birincil; Docker'da `sqlite:////data/autocare.db`) |
| `DATABASE_URL` | `sqlite:///./autocare.db` | Genel ad desteği; `AUTOCARE_DATABASE_URL` varsa o önceliklidir |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Cookie tabanlı oturum için açık origin listesi |
| `CORS_ALLOW_CREDENTIALS` | `true` | Cross-origin isteklerde cookie gönderimine izin verir |
| `LOG_LEVEL` | `INFO` | Uygulama log seviyesi |
| `REQUEST_ID_HEADER` | `X-Request-ID` | Request ID başlığı |
| `SESSION_TTL_SECONDS` | `28800` | Oturum ömrü (8 saat); cookie `Max-Age` ve sunucu kontrolü aynı değeri kullanır |
| `COOKIE_SECURE` | `APP_ENV=production` ise `true` | `Secure` cookie bayrağı; geliştirmede HTTP için `false` |
| `COOKIE_SAMESITE` | `lax` | `lax`, `strict` veya `none` |
| `SESSION_COOKIE_NAME` | `autocare_session` | HttpOnly oturum cookie'si |
| `CSRF_COOKIE_NAME` | `autocare_csrf` | JS'ten okunabilen CSRF cookie'si |
| `RATE_LIMIT_ENABLED` | `true` | Genel API ve auth hız sınırlarını açar/kapatır |
| `RATE_LIMIT_PER_MINUTE` | `300` | Genel API istek sınırı (oturum/IP başına, 1 dakika) |
| `AUTH_IP_LIMIT` | `30` | IP başına başarısız giriş/kayıt denemesi (15 dakika) |
| `AUTH_ACCOUNT_LIMIT` | `5` | Hesap başına başarısız giriş denemesi (15 dakika) |
| `AUTH_WINDOW_SECONDS` | `900` | Başarısız deneme penceresi ve kilit süresi |
| `TRUST_PROXY_HEADERS` | `false` | `X-Forwarded-For` okumayı açar (Docker'da `true`) |
| `TRUSTED_PROXY_HOSTS` | boş | Doğrudan peer IP/CIDR allowlist'i; boşsa fail-closed (hiçbir başlık güvenilmez) |
| `RATE_LIMIT_KEY_SALT` | süreç başında rastgele | Hız sınırı anahtarlarını tuzlar; ham IP/e-posta saklanmaz. Production'da sabit secret verin |
| `HTTP_PORT` | `8080` | Docker'da host'ta açılan tek port (yalnızca nginx) |

- CORS'ta joker (`*`) origin kullanılmaz: `allow_credentials=true` ile yalnızca listelenen origin'lere izin verilir. CSRF başlığı (`X-CSRF-Token`) preflight'ta açıkça izin verilir ve sunucu tarafında zorunlu olarak doğrulanır.

## Kimlik doğrulama ve oturum

Tüm veri endpoint'leri (`vehicles`, `maintenances`, `dashboard`, `reports`) **backend seviyesinde** oturum gerektirir; yalnızca frontend'de gizleme yoktur. `/healthz`, `/readyz` ve `/api/meta/maintenance-types` herkese açıktır.

- **Parolalar:** scrypt (`N=2^14, r=8, p=1`) ile rastgele 16 bayt salt kullanılarak hash'lenir; düz metin saklanmaz. Bu Python derlemesinde `hashlib.scrypt` bulunmadığından `cryptography` kütüphanesi yedek sağlar.
- **Oturum:** stateful'dur. Cookie'de yalnızca rastgele token taşınır; veritabanında SHA-256 özeti, CSRF token'ı, son geçerlilik zamanı ve iptal bilgisi tutulur. Logout sunucuda oturumu iptal eder; süresi dolan/iptal edilen oturumlar `401` döner.
- **Cookie'ler:** oturum cookie'si `HttpOnly + Secure(env) + SameSite`; CSRF cookie'si `Secure(env) + SameSite` ancak JS'ten okunabilir. Giriş sırasında CSRF token'ı döndürülür (rotate edilir).
- **CSRF:** `GET /api/auth/csrf` token'ı cookie'ye yazar. Giriş/kayıt için çift gönderim (header == cookie) zorunludur. Giriş sonrası tüm `POST/PUT/PATCH/DELETE` isteklerinde header hem cookie hem de oturumun token'ı ile eşleşmek zorundadır.
- **Kayıt:** sahiplik izolasyonu tamamlandığı için sınırsızdır. Mevcut araç/bakım kayıtları en küçük id'li kullanıcıya atanmış, silinmemiş veya değiştirilmemiştir.

## Kullanıcı sahipliği ve veri izolasyonu

- `vehicles.owner_id` alanı `users.id`'ye `ON DELETE CASCADE` ile bağlıdır; `(owner_id, plate)` ikilisi benzersizdir. Böylece iki kullanıcı aynı plakayı kullanabilir ve başkasının plakasını denemek `409` ile varlık sızdırmaz.
- Araç, bakım, panel istatistikleri, aylık/maliyet raporları ve araç raporları **veri erişim katmanında** `owner_id` ile filtrelenir; frontend filtresi tek başına güvenlik sağlamaz.
- Başka kullanıcıya ait araç/bakım ID'si ile yapılan her istek (okuma, düzenleme, silme, rapor, PDF verisi) yok sayılır ve `404 Araç bulunamadı.` / `404 Bakım kaydı bulunamadı.` döner. Var olup olmadığı ayırt edilemez.
- Kullanıcı silindiğinde yalnızca o kullanıcının araçları ve bağlı bakımları kapanır; diğer kullanıcıların verileri etkilenmez.

## Hız sınırları, doğrulama ve hata yanıtları (Aşama 4)

- **Genel sınır:** `/api/...` istekleri dakikada 300 istekle sınırlıdır. Geçerli oturum cookie'si varsa anahtar oturum, yoksa IP'dir; böylece aynı NAT arkasındaki kullanıcılar birbirini bloke etmez. `/healthz`, `/readyz`, doküman yolları ve CORS preflight (`OPTIONS`) sayılmaz. Aşımda `429` ve `Retry-After` döner.
- **Brute-force koruması:** giriş/kayıt için IP ve hesap bazında ayrı kayan pencereler kullanılır (varsayılan 15 dakikada 30 / 5 başarısız deneme). Sayaç anahtarları tuzlanmış SHA-256 özetleridir; ham IP, e-posta veya parola bellekte ve loglarda tutulmaz. Başarılı giriş hesap sayacını sıfırlar; CSRF reddi deneme sayılmaz. Bilinmeyen e-posta ile hatalı parola aynı `401` mesajını, kilitli durumlar aynı `429` mesajını üretir — hesap varlığı ayırt edilemez.
- **Girdi doğrulama:** yazma modellerinde bilinmeyen alanlar reddedilir; e-posta, plaka, kontrol karakterleri, bakım tarihi (geleceğe yasak) ve maliyet (en fazla 2 ondalık) sıkılaştırıldı. Yeni kayıt parolası en az bir harf ve bir rakam içermelidir.
- **Standart hata gövdesi:** `detail` alanı (mevcut frontend sözleşmesi) korunur; yanına `code` ve `request_id` eklenir. Örn. `{"detail":"Araç bulunamadı.","code":"not_found","request_id":"..."}`.
- **Güvenli loglama:** istek gövdesi, cookie ve header ham haliyle loglanmaz; hata mesajlarındaki e-posta/parola/token/uzun rastgele değerler maskelenir. 500.log'ları traceback yerine maskelenmiş tür+mesaj içerir.
- **Sayfalama (geriye uyumlu):** `GET /api/vehicles` ve `GET /api/vehicles/{id}/maintenances` parametresiz çağrıda eski **dizi** biçimini döndürür. `?page=1&page_size=20` verildiğinde `{items,total,page,page_size,pages}` envelope'ı gelir. `limit/offset` SQL'e uygulanır, sahiplik filtresi ve `404` davranışı korunur; `page_size` en fazla 100'dur. Araç raporu/PDF tüm bakımları kapsar, sayfalanmaz.

## Şema sürümleri (Alembic)

`backend/alembic.ini` ve `backend/migrations/` altında iki revision vardır:

1. `0001_baseline`: Aşama 2 sonundaki mevcut şema. Canlı DB'de **veri değiştirmeden** `alembic stamp 0001_baseline` ile işaretlenir.
2. `0002_owner_id`: `owner_id` kolonu, FK, indeks ve `(owner_id, plate)` kısıtını ekler; mevcut araçları ilk kullanıcıya atar.

```bash
cd backend
.venv/bin/alembic current          # hangi revision'da olduğunuzu gösterir
.venv/bin/alembic upgrade head     # baseline işaretli DB'yi sahiplik şemasına taşır
```

Migration öncesi SQLite `Connection.backup()` ile yedek alınır; testler geçici DB kopyalarında upgrade/downgrade/upgrade döngüsünü ve satır/ilişki korunmasını doğrular.
- Her yanıtta `X-Request-ID` döner; gelen değer `^[A-Za-z0-9._-]{1,64}$` ile doğrulanır, aksi hâlde sunucu üretir. Aynı kimlik 500/readiness hata loglarına da yazılır.
- Yanıt header'ları: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store`; production'da ayrıca HSTS.
- `/healthz` yalnızca sürecin ayakta olduğunu söyler (DB'ye dokunmaz); `/readyz` `SELECT 1` ile veritabanı hazırlığını kontrol eder ve başarısızlıkta detay sızdırmadan `503` döner.

## Docker / production altyapısı (Aşama 5)

### Mimari

```
İstemci ──:8080──> nginx (reverse proxy, tek güvenlik header katmanı)
                     ├── /api/  ──> backend:8000  (FastAPI, uvicorn, worker=1)
                     └── /      ──> frontend:8080 (statik build + SPA fallback)
                                    backend ──> autocare-data:/data/autocare.db
```

- Sabit etiketler: `python:3.12.8-slim-bookworm`, `node:22.13.1-alpine3.21`, `nginx:1.28.0-alpine3.21-slim`. `latest` kullanılmaz; Node build toolchain'i production imajına taşınmaz.
- Tüm container'lar non-root (`10001:10001`) çalışır; gereksiz yetki/port açılmaz. Host'a yalnızca nginx portu açılır (`HTTP_PORT`, varsayılan 8080).
- `.dockerignore` dosyaları `backup/`, `*.db`, `.venv/`, `node_modules/`, `dist/`, `.env*` ve test artifacts'ı imajlardan dışlar.

### Çalıştırma

```bash
cp .env.example .env      # RATE_LIMIT_KEY_SALT için: openssl rand -hex 32
docker compose up --build -d
docker compose ps
docker compose logs -f
docker compose down       # volume KORUNUR
```

Backend healthcheck'i `/readyz` (DB dahil), frontend ve nginx kendi healthcheck'leriyle çalışır. Nginx yalnızca backend ve frontend `healthy` olduktan sonra başlar.

### Mevcut veriyi volume'a taşıma (yalnızca ilk kurulum)

Mevcut `backend/autocare.db` **asla imaja kopyalanmaz ve otomatik sıfırlanmaz**. Boş bir volume'a mevcut veriyi aktarmak için:

```bash
docker compose run --rm --entrypoint sh \
  -v "$(pwd)/backend/autocare.db:/seed.db:ro" backend \
  -c 'if [ ! -f /data/autocare.db ]; then cp /seed.db /data/autocare.db; fi'

docker compose up --build -d    # entrypoint idempotent `alembic upgrade head` çalıştırır
```

Bu komut yalnızca `/data/autocare.db` yoksa kopya yapar; varsa mevcut veriyi ezmez. Migration'lar her açılışta tekrar çalıştırılabilir (`alembic upgrade head`); downgrade/stamp otomatik yapılmaz.

> **UYARI:** `docker compose down -v` `autocare-data` volume'unu siler ve **tüm kullanıcı/araç/bakım/oturum kayıtlarını kalıcı olarak kaldırır**. Yedek almadan kullanmayın. `docker compose down` ( `-v` olmadan ) veriyi korur.

### Yedekleme ve geri yükleme (Aşama 6)

Yedekleme, ek bağımlılık gerektirmeyen `backend/app/backup.py` aracıyla SQLite **Online Backup API** (`sqlite3.Connection.backup`) kullanılarak alınır. Araç:

- Kaynak veritabanını **yalnızca salt-okunur** açar (`mode=ro`); canlı DB'ye yazmaz, journal/WAL oluşturmaz.
- Yedeği önce geçici dosyaya yazar, `PRAGMA integrity_check` (zorunlu kapı) ve `PRAGMA foreign_key_check` (uyarı) ile doğrular, tablo satır sayılarını ve `alembic_version` değerini raporlar; ancak sonra atomik olarak `autocare-backup-YYYYMMDDTHHMMSSZ.db` adına taşır.
- Var olan bir yedeğin üzerine **yazmaz**; eski yedekleri **silmez/temizlemez** (temizlik bilinçli ve manueldir).
- Yedek dosyasını yalnızca sahibinin okuyabileceği `0600` izniyle bırakır (parola hash'i/oturum token'ları içerebilir).

Yerel (host) yedek ve doğrulama:

```bash
cd backend
.venv/bin/python -m app.backup backup --output-dir backup
.venv/bin/python -m app.backup verify --db backup/autocare-backup-YYYYMMDDTHHMMSSZ.db
```

#### Docker volume'dan Mac'e yedek aktarma

Docker yedeği konteynerin geçici katmanında **bırakılmaz**. Veri volume'u salt-okunur, host `backend/backup/` dizini bind-mount edilerek tek seferlik bir konteyner çalıştırılır; entrypoint (`alembic upgrade head`) **ezilir**, böylece migration çalışmaz ve volume'a yazılmaz:

```bash
# Proje kökünde; volume adını `docker volume ls` ile doğrulayın.
docker run --rm \
  --user "$(id -u):$(id -g)" \
  --entrypoint python \
  -v autocare_autocare-data:/data:ro \
  -v "$(pwd)/backend/backup:/backup" \
  autocare/backend:1.0.0 -m app.backup backup \
  --source sqlite:////data/autocare.db --output-dir /backup
```

Araç, konteyner içinde çıktı dizininin kalıcı bir mount olmasını zorunlu kılar; bind-mount yoksa geçici katmana yazmayı reddeder. Yeni `app/backup.py`'yi içeren imaj henüz build edilmediyse, imajı yeniden oluşturmadan aynı komuta `-v "$(pwd)/backend/app:/app/app:ro"` eklenebilir.

Yedeği **Mac tarafında** doğrulayın (konteyner içindeki doğrulamaya ek olarak):

```bash
cd backend
.venv/bin/python -m app.backup verify --db backup/autocare-backup-YYYYMMDDTHHMMSSZ.db
```

`backend/backup/` hem `.dockerignore` hem de `*.db` kuralıyla imaja/git'e girmez; aktarım yalnızca bind-mount üzerinden yapılır.

#### Geri yükleme (yalnızca yeni kopya)

```bash
cd backend
.venv/bin/python -m app.backup restore \
  --backup backup/autocare-backup-YYYYMMDDTHHMMSSZ.db \
  --target /tmp/autocare-restore-$(date -u +%Y%m%dT%H%M%SZ).db
# --live-db verilmezse yapılandırılmış canlı DB yolu korunur (varsayılan).
```

Araç **canlı DB'nin üzerine hiçbir koşulda yazmaz** ve `--force` seçeneği bilinçli olarak yoktur:

- Hedef mevcutsa reddeder; her zaman var olmayan yeni bir hedef ister.
- Hedef canlı DB yoluysa veya yedek dosyasının kendisiyse reddeder.
- Geri yüklenen kopyayı `integrity_check`, satır sayıları ve `alembic_version` ile yedeğe karşı doğrular.

Canlıya alma bilinçli, manuel bir operasyondur ve araç bunu yapmaz. Gerekirse şu sıra izlenir: backend'i durdurun, mevcut canlı DB'nin ayrı bir kopyasını alın, doğrulanmış yedeği volume'a kopyalayın, backend'i başlatın:

```bash
docker compose stop backend
docker run --rm --entrypoint sh \
  -v autocare_autocare-data:/data \
  -v "$(pwd)/backend/backup:/backup:ro" \
  autocare/backend:1.0.0 -c \
  'cp /data/autocare.db /backup/pre-restore-$(date -u +%Y%m%dT%H%M%SZ).db'
docker run --rm --entrypoint sh \
  -v autocare_autocare-data:/data \
  -v "$(pwd)/backend/backup:/backup:ro" \
  autocare/backend:1.0.0 -c \
  'cp /backup/autocare-backup-YYYYMMDDTHHMMSSZ.db /data/autocare.db'
docker compose start backend
```

### Nginx ve proxy güveni

- `/api/` prefix'i korunarak backend'e geçer; mevcut endpoint yolları ve standart hata gövdesi bozulmaz. React Router için `try_files ... /index.html` SPA fallback'i vardır.
- İstemci `X-Forwarded-For` başlığı nginx tarafında `$remote_addr` ile **ezilir**. Backend bu header'a yalnızca `TRUST_PROXY_HEADERS=true` ve doğrudan peer `TRUSTED_PROXY_HOSTS` (nginx IP'si `172.28.0.10`) içindeyse güvenir. Liste boşsa fail-closed. Uvicorn `--no-proxy-headers` ile başlatılır; böylece gerçek peer görünür kalır.
- Gelen `X-Request-ID` korunur, yoksa nginx `$request_id` üretir; yanıtta FastAPI aynı değeri döndürür.
- `client_max_body_size 2m`; connect 5s, send/read 30s timeout'ları tanımlıdır.

### CSP ve güvenlik header'ları

- CSP yalnızca reverse proxy'nin HTML/statik location'ında tanımlanır: `default-src 'self'`, `script-src 'self'`, `style-src 'self'`, `img-src 'self' data:`, `font-src 'self' data:`, `connect-src 'self'`, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`. `unsafe-inline`/`unsafe-eval` yoktur.
- API yanıtlarında aynı güvenlik header'ları FastAPI katmanından gelir; **iki katmanda çelişkili tanım yoktur** (nginx header'ları yalnızca `location /` içinde, API'de `add_header` yok).
- HSTS `max-age=31536000; includeSubDomains` olarak hem API (production) hem statik yanıtlarda aynı değerle gönderilir; yalnızca HTTPS üzerinde etkilidir.
- Yerel HTTP smoke testinde `COOKIE_SECURE=false` gerekir (Secure cookie HTTP'de saklanmaz); gerçek HTTPS'te `true` bırakılır. CORS varsayılanı `http://localhost:8080`'dur; same-origin erişimde cookie/CSRF akışı çalışır.

## Özellikler

- Araç ekleme, listeleme, düzenleme ve silme
- Araç bazında bakım kaydı ekleme ve bakım geçmişini görüntüleme
- Bakım türü, tarih, kilometre ve maliyet bilgileri
- Panel ekranında toplam araç / bakım / maliyet istatistikleri
- Araç bazında ve filo genelinde bakım giderleri backend'de hesaplanır
- Son 12 ayın aylık bakım harcamaları responsive çubuk grafikle gösterilir
- Araç detayında toplam gider, kayıt sayısı, ortalama maliyet ve tür bazında döküm
- Araç bakım geçmişini Türkçe karakterleri destekleyen PDF olarak indirme
- Yaklaşan ve gecikmiş bakımların listelenmesi; karta tıklayınca ilgili aracın bakım geçmişi açılır ve kayıt vurgulanır
- Araçlarda plaka / marka / model üzerinden anlık arama (Türkçe karakter duyarsız)
- Bakım geçmişinde türe ve tarih aralığına göre filtreleme; filtreler tek tıkla temizlenebilir
- Kayıtlı araç yoksa panelde ve araçlar sayfasında yönlendirmeli boş başlangıç ekranı
- Bakım türleri backend'deki tek kaynaktan (`config.py`) alınır; form seçenekleri API'den yüklenir
- Modal pencerelerde `Escape` ile kaplama, klavye odağı yönetimi ve sayfa kaydırma kilidi
- Ağ/sunucu hataları için Türkçe, kullanıcı dostu hata mesajları

## Bakım durumu hesaplama

Son bakım kaydına göre, **bakım türüne ait** eşikler kullanılır:

| Bakım türü | Gecikmiş (km / gün) | Yaklaşan (%80) |
|---|---|---|
| Yağ Değişimi | 10.000 km / 365 gün | 8.000 km / 292 gün |
| Fren Bakımı | 20.000 km / 730 gün | 16.000 km / 584 gün |
| Lastik Değişimi | 30.000 km / 1.460 gün | 24.000 km / 1.168 gün |
| Hava Filtresi | 15.000 km / 365 gün | 12.000 km / 292 gün |
| Periyodik Servis | 10.000 km / 365 gün | 8.000 km / 292 gün |
| Diğer / bilinmeyen tür | 10.000 km / 365 gün | 8.000 km / 292 gün |

**Not:** Bu değerler örnek varsayılanlardır; gerçek araç bakım aralıklarını yansıtmaz. Üretici önerileri marka, model ve kullanım koşullarına göre değişir.

Eşikler `backend/app/config.py` içinde merkezi olarak tanımlıdır. Şema değişikliği gerekmez; mevcut bakım kayıtlarının türü kullanılarak hesaplama yapılır.

## Raporlama

- Aylık gider serisi daima **12 ay** döner (içinde bulunulan ay dahil); harcama olmayan aylar 0 olarak gelir. Ay hesabı yıl geçişlerini de kapsar.
- Maliyet toplamları SQL tarafında `Decimal` ile toplanır, API'ye 2 haneli sayı olarak aktarılır; para birimi arayüzde ve PDF'te `₺` (Türk lirası) olarak gösterilir.
- PDF dışa aktarımı yeni bir bağımlılık kullanmaz: rapor tarayıcının kendi fontlarıyla canvas'a çizilir, ardından küçük bir PDF yazıcı ile indirilebilir dosyaya dönüştürülür. Türkçe karakterler ve `₺` bu sayede doğru görünür.
- PDF, geçmişte uygulanmış tür/tarih filtrelerini ve yalnızca görünen kayıtları içerir; üstteki maliyet özeti aracın **tüm** kayıtlarını kapsar.

## Klasör yapısı

```
backend/app/settings.py   Ortam tabanlı yapılandırma (env, CORS, docs, log, oturum)
backend/app/security.py   scrypt parola hash'i ve token yardımcıları
backend/app/ratelimit.py  Bağımlılıksız kayan pencere sınırları ve başarısız giriş takibi
backend/app/errors.py     Standart hata gövdesi (detail + code + request_id)
backend/app/logging_utils.py  Log maskleme (parola, e-posta, token)
backend/app/models.py     SQLAlchemy modelleri (Vehicle[owner_id], Maintenance, User, Session)
backend/migrations/       Alembic baseline ve owner_id migration'ı
backend/app/schemas.py    Pydantic doğrulama ve response şemaları
backend/app/crud.py       Veritabanı işlemleri ve panel hesaplaması
backend/app/auth.py       Oturum/CSRF bağımlılıkları ve cookie yardımcıları
backend/app/routers/      auth, vehicles, maintenances, stats, meta, reports
backend/app/main.py       Uygulama, CORS ve hata yönetimi
backend/app/backup.py     SQLite Online Backup API ile yedek/doğrula/geri yükle (salt-okunur)
backend/backup/           Host'taki doğrulanmış yedekler (imaja/git'e girmez)
backend/tests/test_backup.py  Yedekleme/geri yükleme testleri (geçici DB kopyaları)
backend/Dockerfile        Production API imajı (non-root, migration entrypoint)
backend/docker-entrypoint.sh  /data izin kontrolü + idempotent alembic upgrade
backend/.dockerignore     Veritabanı/yedek/sır imaja girmez
compose.yaml              backend + frontend + nginx servisleri, kalıcı volume
nginx/nginx.conf          Reverse proxy, CSP/HSTS, XFF kısıtı, SPA fallback
nginx/Dockerfile          Proxy imajı (non-root)
frontend/Dockerfile       Node build + nginx çok aşamalı imaj
frontend/nginx.conf       Statik sunucu + React Router fallback
frontend/.dockerignore    node_modules/dist/test imaja girmez
frontend/src/api.ts       REST istemcisi, cookie/CSRF, hata mesajları ve isteğe bağlı sayfalama
frontend/src/auth/        AuthContext (oturum durumu, giriş/çıkış)
frontend/src/pdf.ts       Bağımlılıksız PDF yazıcı (canvas → PDF)
frontend/src/report.ts    PDF rapor sayfalarının çizimi
frontend/src/filters.ts   Araç araması ve bakım filtreleri (saf fonksiyonlar)
frontend/src/hooks/       Bakım türlerini API'den yükleyen hook
frontend/src/pages/       Dashboard, Vehicles, Login
frontend/src/components/  Formlar, kartlar, modal, grafik ve düzen bileşenleri
```

## API özeti

| Metot | Endpoint |
|---|---|
| GET | `/api/auth/csrf` |
| POST | `/api/auth/register` |
| POST | `/api/auth/login` |
| POST | `/api/auth/logout` |
| GET | `/api/auth/me` |
| GET / POST | `/api/vehicles` (GET: isteğe bağlı `page`, `page_size`) |
| GET / PUT / DELETE | `/api/vehicles/{id}` |
| GET / POST | `/api/vehicles/{id}/maintenances` (GET: isteğe bağlı `page`, `page_size`) |
| PUT / DELETE | `/api/vehicles/{id}/maintenances/{maintenance_id}` |
| GET | `/api/dashboard` |
| GET | `/api/meta/maintenance-types` |
| GET | `/api/reports/vehicle-costs` |
| GET | `/api/reports/monthly-costs` |
| GET | `/api/vehicles/{id}/report` |
| GET | `/healthz` (liveness) |
| GET | `/readyz` (veritabanı readiness) |

Bakım eklenirken veya düzenlenirken girilen kilometre araç kilometresinden yüksekse araç kilometresi aynı transaction içinde güncellenir. Araç kilometresi, kayıtlı bakımların en yüksek kilometresinin altına indirilemez. Bakım silindiğinde araç kilometresi düşürülmez.

Hata durumları: `401` oturum yok/süresi doldu veya kimlik bilgisi hatalı, `403` CSRF, `404` kayıt yok veya başka kullanıcıya ait, `409` aynı kullanıcı için yinelenen plaka/e-posta, `422` geçersiz veri, `429` hız/deneme sınırı, `500` beklenmeyen hata. Tüm gövdelerde `detail`, `code` ve `request_id` bulunur.

## Testler

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q        # API/auth/CSRF, izolasyon, migration, rate limit, pagination, yedekleme/geri yükleme ve regresyon; geçici DB kullanır

cd ../frontend
npm test                   # API/auth/CSRF, sayfalama uyumluluğu, arama/filtre, PDF ve tarih testleri (node:test, ek bağımlılık yok)
npm run build              # TypeScript kontrolü + üretim derlemesi
```

Docker (opsiyonel, Docker Engine + Compose v2 gerektirir):

```bash
docker compose up --build -d
docker compose ps                 # healthcheck durumları
docker compose logs -f            # tüm servislerin logları
docker compose down               # volume korunur
# docker compose down -v         # VERİTABANINI SİLER — dikkat!
```

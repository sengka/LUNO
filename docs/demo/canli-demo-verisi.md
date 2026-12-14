# Canlı demo verisi, yedek alma ve geri yükleme (#374)

Final demosunda ekranların dolu görünmesi için canlı (Supabase) veritabanına **uydurma** bir şirketin verisi yüklenir. Komut: `python -m app.demo_seed` (`backend/app/demo_seed.py`).

`python -m app.seed` komutundan farkı:

| | `app.seed` | `app.demo_seed` |
|---|---|---|
| Nerede | Yalnızca yerel geliştirme | Yerel ve canlı |
| Mevcut veri | `--reset` her şeyi siler | Hiçbir şeye dokunmaz, yalnızca demo verisini ekler/siler |
| Şifre | Kodda (`Luno1234`) | `DEMO_PASSWORD` ortam değişkeni, koda ve depoya yazılmaz |
| E-posta adresleri | `@ornek.com` | `@example.com` (RFC 2606: gerçek kimseye e-posta gitmez) |
| Kişiler | Ekip üyelerinin adları | Uydurma kişiler |
| Canlıda yazma | Engel yok | `--onayla` olmadan yazmaz |

## Demo verisinde ne var?

Tarihler komutun çalıştırıldığı güne göre hesaplanır. Bu yüzden veri **demodan kısa süre önce** tazelenmelidir (aşağıdaki 5. adım).

**Hesaplar** (şifre: yükleme sırasında `DEMO_PASSWORD`'e verilen değer)

| Hesap | Rol | Kapasite |
|---|---|---|
| `deniz.arslan@example.com` | Yönetici, Proje Yöneticisi | — |
| `selin.kaya@example.com` | Yönetici, Scrum Master | — |
| `burak.yildiz@example.com` | Backend Geliştirici | 13 |
| `elif.sahin@example.com` | Frontend Geliştirici | 13 |
| `mert.ozturk@example.com` | Mobil Geliştirici | 8 (kapasitesi aşılmış) |
| `zeynep.celik@example.com` | UI/UX Tasarımcı | 13 |
| `can.aydin@example.com` | Test Uzmanı | 13 |
| `ece.korkmaz@example.com` | DevOps | — |

**Projeler**

- **E-Ticaret Mobil Uygulaması** (Deniz): ana demo projesi. 4 sprint; Sprint 1 ve 2 bitmiş, Sprint 3 aktif, Sprint 4 planlı. Görevlerin her durumu, alt görevler, bağımlılık, etiketler, yorumlar, bildirimler var. Ayrıca onay bekleyen bir öneri ve reddedilmiş bir öneri var.
- **Kurumsal Web Sitesi Yenileme** (Selin): yeni başlamış küçük proje.
- **İç Eğitim Portalı** (Deniz): neredeyse bitmiş proje, dashboard'da yüksek ilerleme gösterir.

**Ekranlarda görülecekler**

| Ekran | Hangi hesapla | Ne görünür |
|---|---|---|
| Dashboard | Deniz | 2 proje ve ilerleme yüzdeleri, okunmamış bildirim |
| Bugün ne yapmalıyım | Elif | 3 yaklaşan görev |
| Kanban, takvim, Gantt | Deniz | Dört sütun dolu, aktif sprint filtresi |
| Risk | Deniz | Teslimi geçmiş "Anlık bildirim altyapısı" (yüksek risk) |
| İş yükü ve dağılım önerisi | Deniz | Mert kapasitesini aşmış (13 / 8); bir görevi Can'a önerilir |
| Kapasite uyarısı | Deniz | Mert'e yeni puanlı görev atamak 409 uyarısı verir |
| Sprint ilerlemesi | Deniz | Sprint 1 ve 2 %100, Sprint 3 devam ediyor |
| Raporlar | Deniz | Son haftalarda tamamlanan görevler |
| Bildirimler | Elif, Ece | Atama, yorum, teslim yaklaşıyor, güncellenmeyen görev |
| Onay bekleyen öneri | Deniz | Mert'in "Karanlık tema desteği" önerisi |

Demo hesapları yalnızca demo projelerinin üyesidir; ekibin gerçek projelerini görmez, ekip de demo projelerini görmez.

## Canlıya yükleme adımları

Bu adımları canlı veritabanı bilgisine erişimi olan kişi (Salih veya Sena) yapar. Bağlantı adresi ve şifreler **hiçbir dosyaya, commit'e veya sohbete yazılmaz**; yalnızca o terminal oturumunda ortam değişkeni olarak verilir.

### 0. Hazırlık

- Supabase'te **Connect > Session pooler** bağlantı adresini alın (README > Canlı yayın > 1).
- Yedek için `pg_dump` ve `pg_restore` gerekir. Sürümleri Supabase'in PostgreSQL sürümüyle aynı veya daha yeni olmalı. Supabase sürümü: **Project Settings > Infrastructure**. Kontrol: `pg_dump --version`.
- Backend klasöründe sanal ortam açık olmalı: `cd backend`, ardından `source .venv/Scripts/activate` (Windows Git Bash).

Ortam değişkenleri (aynı terminalde, komuta yazmadan):

```bash
# psql/pg_dump biçimi: postgresql://...  (Supabase'ten kopyalanan adres, sonuna ?sslmode=require)
export PGURL='postgresql://...:...@...pooler.supabase.com:5432/postgres?sslmode=require'
# Uygulama biçimi: aynı adresin başı postgresql+psycopg2://
export DATABASE_URL='postgresql+psycopg2://...:...@...pooler.supabase.com:5432/postgres?sslmode=require'
export SECRET_KEY='herhangi-bir-deger'   # komut yalnızca ayar okumak için ister
export DEMO_PASSWORD='...'               # demo hesaplarının şifresi, en az 8 karakter
```

### 1. Yedek al

```bash
pg_dump --format=custom --no-owner --no-privileges --table='public.*' \
  --file=luno-yedek-$(date +%Y%m%d-%H%M).dump "$PGURL"
python -m app.demo_seed --sayim > sayim-once.txt
```

`--table='public.*'` yalnızca uygulamanın tablolarını alır; Supabase'in kendi şemalarına dokunmaz. Yedek dosyası kişisel veri içerir: GitHub'a koymayın, demo bitince silin.

### 2. Kuru çalıştırma (hiçbir şey yazmaz)

```bash
python -m app.demo_seed
```

Çıktıda **veritabanı adresinin Supabase olduğunu** ve "Demo verisi yüklü mü: hayır" yazdığını kontrol edin.

### 3. Yükle

```bash
python -m app.demo_seed --yukle --onayla
```

Her şey tek işlemde yapılır; bir hata olursa hiçbir şey yazılmaz. Demo verisi zaten varsa komut durur.

### 4. Kontrol

- Canlı sitede `deniz.arslan@example.com` ile giriş yapın; yukarıdaki tabloda yazanları görün.
- Ekibin kendi hesaplarıyla giriş yapıp kendi projelerinin değişmediğini görün.
- `python -m app.demo_seed --sayim` ile satır sayılarına bakın.

### 5. Demo günü tazeleme

Tarihler yükleme gününe göre olduğu için demodan bir gün önce veya demo sabahı:

```bash
python -m app.demo_seed --yukle --yenile --onayla
```

Bu komut yalnızca demo kullanıcılarını ve demo projelerini silip yeniden ekler. Demo projesine demo dışı biri üye eklenmişse güvenlik için hiçbir şey silmez ve durur.

### 6. Demo sonrası

```bash
python -m app.demo_seed --sil --onayla
```

## Sorun olursa: yedekten geri yükleme

```bash
pg_restore --clean --if-exists --no-owner --no-privileges --exit-on-error \
  --dbname="$PGURL" luno-yedek-AAAAGG-SSDD.dump
python -m app.demo_seed --sayim > sayim-sonra.txt
diff sayim-once.txt sayim-sonra.txt   # fark çıkmamalı
```

`--clean --if-exists` yalnızca yedekteki tabloları silip yedekteki haliyle yeniden oluşturur; Alembic sürümü (`alembic_version`) de geri gelir. Geri yüklemeden sonra canlı sitede giriş yapıp kontrol edin. Render'daki backend'in yeniden başlatılmasına gerek yoktur.

## Yerel deneme sonuçları (2 Aralık 2026)

Yerel PostgreSQL 16 üzerinde, örnek veri (`app.seed`) yüklü bir veritabanında denendi:

| Deneme | Sonuç |
|---|---|
| `--onayla` olmadan PostgreSQL'e yükleme | Yazmadı, uyarı verdi |
| `DEMO_PASSWORD` olmadan yükleme | Yazmadı, uyarı verdi |
| Yükleme | 8 kullanıcı, 3 proje, 6 sprint, 39 görev, 9 etiket, 7 yorum, 10 bildirim |
| İkinci kez yükleme | Yazmadı ("zaten yüklü") |
| `--yukle --yenile` ve `--sil` | Yalnızca demo verisi silindi; örnek verinin 11 kullanıcısı, 2 projesi ve 19 görevi aynı kaldı |
| Dashboard, Bugün ne yapmalıyım, iş yükü, sprint, risk, rapor, bildirim uç noktaları | Hepsi dolu döndü |
| Yedeği boş veritabanına geri yükleme | Tüm tabloların satır sayıları aynı, `alembic current` = head, `alembic check` temiz |
| Bozulmuş veritabanını (demo verisi silinmiş, yorumlar ve etiketler silinmiş) yedekten geri alma | Satır sayıları yedekle aynı, demo ve örnek hesaplarla giriş çalıştı, yeni kayıtların id'leri doğru devam etti |

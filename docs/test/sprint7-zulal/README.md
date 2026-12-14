# Sprint 7 — kalan entegrasyonların doğrulaması

Güncelleme: 30 Kasım 2026. Kapsam: #278, #281, #287, #292. PR #317 ile kabul edilen özellikler yeniden uygulanmadı.

## Bağımlılıklar ve değişiklik

- Esma'nın [#291](https://github.com/sengka/LUNO/issues/291) ve [#283](https://github.com/sengka/LUNO/issues/283) işleri [PR #320](https://github.com/sengka/LUNO/pull/320) ile develop'a birleşti (9ec98ec). İki API bağımlılığı da kalktı.
- Güncel sözleşme 12. bölüm, gerçek dashboard/workload şemaları ve kapasite kontrolü karşılaştırıldı. /me/today dizisi mevcut frontend ile uyumlu; teslim tarihi/öncelik sırası backend'den geldiği gibi korunur.
- Yönetici ve proje üyeliği denetiminden sonra proje detayına gerçek /projects/:id/workload özeti eklendi. open_points ve is_over_capacity doğrudan API'den alınır; frontend hesaplama/sıralama üretmez.
- Null kapasite “Kapasite tanımsız”dır; oran ve aşım gösterilmez. Sıfır ayrı gösterilir. Güncel backend/veritabanı kapasiteye yalnız pozitif değer veya null kabul eder; sıfır gerçek API verisi olarak oluşturulmadı, savunmacı UI davranışı birim testindedir.
- PR #319 ile gelen kapasite düzenleyicisi ve atama uyarısı korunur. Ortak görev sorgu anahtarı workload'u da kapsar; durum/atama/kapasite mutasyonları özeti yeniler.
- PR #317 ve #320 yorumlarında ek düzeltme talebi yok; Sena onayları mevcut.

## Gerçek tarayıcı ve API kanıtı

Geliştirme veritabanından ayrı SQLite veritabanı, üç yerel test kullanıcısı, tek proje ve dört görevle gerçek uygulama çalıştırıldı. Veri üretimi ORM ile yalnız bu izole veritabanına yapıldı. Geliştirme verileri ve .env değiştirilmedi; seed/reset kullanılmadı; LUNO-api-test'e dokunulmadı. Bu entegrasyon için migration gerekmedi.

- Yönetici girişinde /me/today başarılı: gecikmiş görev önce, aynı teslim tarihindeki yüksek öncelikli görev düşükten önce. Başka kullanıcıya atanmış dördüncü görev listede yok. Görev bağlantısı gerçek detay ekranını açtı.
- Görevi olmayan ekip üyesiyle giriş: “Bugün için acil görevin yok.” gerçek boş API yanıtıyla gösterildi.
- Gerçek TODO → DONE: detay risk rozeti kalktı; Done kartında rozet yok; risk listesi ve bugün listesinden görev çıktı. Proje ilerlemesi %25 oldu. Workload açık eforu 10'dan 7'ye düştü.
- Gerçek DONE → TODO: detay ve kartta güncel Yüksek risk geri geldi; risk listesi ve bugün listesi görevi tekrar gösterdi. Proje ilerlemesi %0, workload 10 puan oldu. Tarayıcı sayfasını yenileyerek önbelleği sıfırlamaya ihtiyaç duyulmadı.
- Risk filtresi Yüksek seçildi; gerçek sonuç listesinden görev detayına gidildi.
- 5 puanlık görev, 3/5 yüklü üyeye atanırken gerçek 409 CAPACITY_EXCEEDED yanıtı “8/5, 3 puan aşım” uyarısını gösterdi. “Yine de ata” ile işlem başarılı oldu. Proje iş yükü 8/5 ve “Kapasite aşıldı” olarak yenilendi.
- Tanımsız kapasiteli üyelerde gerçek açık efor gösterildi, yanıltıcı kapasite oranı/uyarısı gösterilmedi.
- Masaüstü ve 390×844 mobil bugün/risk/workload görünümleri incelendi. Kanban ve üye tablosunun mevcut yatay kaydırma düzeni korundu.

## Otomatik kontroller ve sınırlar

- npm --prefix frontend test: 25 başarılı (5 dosya). Yeni workload testleri: null/0/pozitif kapasite, API aşım kararı, eşit kapasite, yüklenme/boş/hata ve tekrar deneme. Mevcut testler API sıra koruması, detay bağlantısı, Done rozetini kapsar.
- npm --prefix frontend run build: başarılı; mevcut 500 kB paket boyutu uyarısı.
- npm --prefix frontend run lint: başarılı; mevcut button/badge/tabs Fast Refresh uyarıları (3).
- Backend test_me_today.py, test_capacity_exceeded.py, test_risks_endpoint.py: 75 başarılı; iki mevcut deprecation uyarısı. İn-memory SQLite fixture kullanılır. Oturum/üyelik/yönetici yetkileri, tarih/öncelik sırası, tanımsız kapasite, aşım/onay, workload sayımları ve risk filtreleri dahil.
- Backend test_capacity_undefined.py: ayrıca 6 başarılı (toplam 81 ilgili backend testi); bir mevcut deprecation uyarısı. Tanımsız kapasitede atama ve görev oluşturma engellenmez.
- Hata/tekrar deneme davranışı otomatik frontend testleriyle doğrulandı; bu oturumda tarayıcıda API kesintisi oluşturulmadı. Eski 404 görüntüleri tarihsel kanıttır, güncel başarı durumu olarak kullanılmaz.
- git diff --check başarılı. CI sonucu PR açıklamasında takip edilir. Görevler otomatik kapatılmadı; merge yapılmadı.

## Güncel ekran görüntüleri

| Kanıt | Görüntü |
| --- | --- |
| Başarılı bugün listesi ve sıra | [followup-today.jpg](followup-today.jpg) |
| Done detayında rozet yok | [followup-done-detail.jpg](followup-done-detail.jpg) |
| Done kartı, risk listesi, güncellenmiş iş yükü | [followup-done-board.jpg](followup-done-board.jpg) |
| Yeniden açılınca risk geri geldi | [followup-reopened-detail.jpg](followup-reopened-detail.jpg) |
| Gerçek kapasite 409 uyarısı | [followup-capacity-warning.jpg](followup-capacity-warning.jpg) |
| Onaylı atama sonrası 8/5 iş yükü | [followup-workload.jpg](followup-workload.jpg) |
| Mobil bugün listesi | [followup-mobile-today.jpg](followup-mobile-today.jpg) |
| Mobil proje/risk/iş yükü | [followup-mobile-project.jpg](followup-mobile-project.jpg) |
| Gerçek boş bugün listesi | [followup-empty-today.jpg](followup-empty-today.jpg) |

## Önceki kayıtların durumu

27 Kasım PR #317 testlerinde /me/today ve workload 404 dönüyordu; bu yüzden başarılı liste ve gerçek mutasyon kontrolü bekliyordu. Yukarıdaki 30 Kasım kontrolleri bu bekleyenleri tamamlar. Eski today-api-error.jpg, today-mobile-error.jpg, risks-and-capacity.jpg, risk-detail.jpg, done-no-risk.jpg yalnız önceki PR'ın tarihsel kanıtlarıdır.

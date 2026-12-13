# #344 / #361 — Arama ve rapor dışa aktarma doğrulaması

13 Aralık 2026. Branch: zulal → develop. Başlangıç git durumu temizdi; develop 7f0a5d7 fast-forward ile alındı. Repo README, PR şablonu, #344/#361 ve #44/#49 okundu; görev yorumları boştu. Mevcut ekip PR'larında aynı frontend kapsamı yoktu. API sözleşmesi v1.9'un 6.1 ve 10.4 bölümleri gerçek backend ile karşılaştırıldı.

## Uygulama

- Mevcut görev alanına görev adı, kişi, durum, öncelik, etiket ve mockup'taki sprint filtresi eklendi. Filtreler VE olarak gerçek /projects/:id/tasks isteğine gider; API total/page/limit ve sırası kullanılır. 12 kartlık sayfa, önceki/sonraki, toplam sonuç, boş/hata/tekrar deneme vardır.
- Arama 300 ms bekler; eski sorgular ayrı önbellek anahtarları ve AbortSignal ile yeni sonucu ezmez. Filtre değişince sayfa 1 olur. Filtreler/sayfa URL'de tutulur; tarayıcı geri düğmesiyle detaydan dönüşte korunur.
- Filtreli arama sonuçları sayfalı kart listesidir; taşımak için Filtreleri temizle ile mevcut Kanban'a dönülür. Mevcut Kanban sıralama/taşıma kodu değiştirilmedi. Projenin risk listesi ve filtresi ayrı olarak korunur.
- Kişi ve dönem raporlarında ayrı PDF/Excel düğmeleri vardır. Kişi raporu sprint_id; dönem raporu period/date gönderir. Mevcut AdminRoute ve backend yönetici/proje üyeliği denetimi korunur.
- Ortak API istemcisi JWT ile indirir. Beklerken tekrar tıklama engellenir; hata anlaşılır gösterilir, tekrar denenebilir. Dosya MIME türü, PDF/ZIP imzası, uzantı ve boş yanıt kontrol edilir; JSON dosya diye indirilmez. Content-Disposition adı güvenli biçimde ayrıştırılır; yoksa uygun uzantılı yedek ad kullanılır. Bağlantı ve geçici URL temizlenir.

## Ortam ve veri koruması

Geliştirme veritabanı ve .env değiştirilmedi. Seed/reset ve LUNO-api-test erişimi yok. Yeni izole .local-backups/qa-s9-344361-20261213.db kullanıldı; metadata yalnız bu yeni veritabanında oluşturuldu. Geliştirme migration'ı gerekmedi. qa_fixture.py yalnız yeni, adı qa-s9-344361 içeren SQLite dosyasında çalışır; mevcut dosyayı değiştirmeyi reddeder. Fixture: 4 yerel test hesabı, 1 proje, 2 sprint, 18 görev. Şifre yalnız izole test hesaplarında kullanılan bilinen demo şifresidir; gerçek hesap veya token içermez.

Güncel backend requirements mevcut .venv'ye kuruldu (openpyxl/reportlab/APScheduler dahil); frontend'e yeni paket eklenmedi. Zaman aşımı yaşayan ilk pip indirmesi daha uzun süreyle tekrar edilip tamamlandı.

## Gerçek tarayıcı kontrolleri

- Yöneticiyle giriş, görev adı + kişi + durum + öncelik + etiket + sprint birlikte: 15 görev, 12+3 olarak iki sayfa. İkinci sayfadaki görev #1 gerçek detayına açıldı.
- Sonuç yok: gerçek 0 yanıtında Eşleşen görev yok. Temizleme sonrası asıl Kanban döndü.
- Kanban'da klavyeyle gerçek görev #1 TODO → IN_PROGRESS taşındı. Backend yanıtından sonra risk Yüksek → Orta oldu; risk filtresinde Yüksek seçildi. İzole veriler dışında mutasyon yapılmadı.
- 390×844 mobil arama + etiket ve tek sonuç incelendi. Rapor indirme düğmeleri mobilde görüldü; mevcut tablo yatay kaydırması korundu.
- Ekip üyesiyle arama başarılı; rapor rotası yönetici yetki ekranıyla engellendi.
- Yalnız QA backend durdurularak gerçek ağ hatası üretildi. Arama hatası boş başarıya çevrilmedi. Aynı backend yeniden başlatıldı; Tekrar dene başarılı boş sonuca döndü.
- Son URL koruma düzeltmesinden sonra ekip üyesiyle ?search=Arama&status=TODO&page=2 açıldı. Detay #2 → tarayıcı geri: aynı filtre, 2. sayfa ve 14 toplam / 2 sayfa kaldı (görev #1 artık IN_PROGRESS olduğundan TODO toplamı 14).

## Gerçek rapor dosyası kontrolleri

Dört indirme düğmesi gerçek API'yi çağırdı; backend erişim kaydı seçili MEMBERS+sprint_id=1 ve PERIOD+DAILY+2026-12-13 parametrelerini doğruladı. Tarayıcı hata göstermedi. Ancak tarayıcı aracının download olayı yanıt vermedi; tarayıcı üzerinden diske kaydetme hedefi doğrulanamadı. Bu kontrol başarılı sayılmıyor.

Aynı gerçek API üzerinden dosyalar ayrıca indirildi ve aşağıdaki gibi açıldı:

- qa-members.pdf / qa-members.xlsx: sprint 1. Ayşe: 14 TODO, 1 IN_PROGRESS, 0 REVIEW_TESTING, 1 DONE, 5 tamamlanan efor. Can: tüm sayımlar 0; sprint 2 görevleri dışlandı.
- qa-period.pdf / qa-period.xlsx: DAILY, 2026-12-13 – 2026-12-13; 17 oluşturulan ve 1 tamamlanan. 1 Aralık kaydı dışlandı.
- Excel: openpyxl ile açıldı; worksheet/cell değerleri, tarihler ve sayımlar assert ile doğrulandı.
- PDF: pypdf ile her iki dosya 1 sayfa olarak açıldı; Türkçe metin ve dönem/sayımlar doğrulandı. Poppler ile PNG'ye render edilip tablolar ve Türkçe karakterler görsel incelendi; taşma/kırpılma görülmedi.
- API: ekip üyesi ve proje dışı yönetici export için 403 aldı. Ekip üyesi birleşik filtreli ikinci sayfayı gerçek API'den alabildi.
- İndirme yüklenmesi, tekrar tıklama, hata/yeniden deneme, JWT başlığı, JSON/yanlış MIME/imza engeli, dosya adı ve URL temizliği otomatik frontend testleriyle doğrulanır; bunlar tarayıcı indirme hedefi testi olarak sunulmaz.

## Otomatik testler

- Frontend: 47 başarılı (10 dosya); TaskSearch, ReportDownloads, ortak indirme istemcisi ve mevcut regresyon testleri.
- Backend: test_task_search_filters.py, test_report_exports.py, test_kanban_ordering.py: 39 başarılı; 3 mevcut deprecation uyarısı. İn-memory SQLite kullanır.
- Build başarılı; mevcut >500 kB paket boyutu uyarısı. Lint başarılı; mevcut button/badge/tabs Fast Refresh uyarıları (3).
- git diff --check başarılı. CI son commit için PR üzerinde takip edilecek.

## Kanıtlar

[Arama masaüstü](search-desktop.jpg), [ikinci sayfa](search-page2.jpg), [görev detayı](search-detail.jpg), [boş sonuç](search-empty.jpg), [mobil arama](search-mobile.jpg), [gerçek hata](search-error.jpg), [Kanban taşıma sonrası](kanban-after-search.jpg), [rapor masaüstü](reports-desktop.jpg), [mobil rapor](reports-mobile.jpg), [üye yetki engeli](reports-member-denied.jpg).

[PDF dönem render](qa-period-render.png), [PDF kişi render](qa-members-render.png), [PDF dönem](qa-period.pdf), [PDF kişi](qa-members.pdf), [Excel dönem](qa-period.xlsx), [Excel kişi](qa-members.xlsx).

## Sonraki aşama — yalnız API notu

- #351: #350 (Esma) modeli ve 0011 migration'ı #386 ile birleşti; fakat güncel sözleşme 1.7/9.4 ve notifications.py koduna göre GET/PATCH /notifications/preferences henüz uygulanmadı. Sonraki frontend entegrasyonunun API bağımlılığı sürüyor: https://github.com/sengka/LUNO/issues/350 .
- #364: #363 (Emre Kaan) tamamlandı; POST/DELETE /tasks/:id/dependencies, depends_on alanı ve döngü denetimleri develop'ta hazır (eadb7b7, PR #382). API engeli görünmüyor: https://github.com/sengka/LUNO/issues/363 .

Bu iki sonraki görev uygulanmadı. Görevler kapatılmadı; PR taslak kalır, merge yapılmaz.

## Süreç temizliği

Bu oturumun backend launcher 2704/10056, worker 13348/19952 ve frontend 4284 süreçleri kimlik/komut satırı doğrulanarak durduruldu. Test sekmeleri kapatıldı; ortak tarayıcı kapatılmadı. 5173/8000 portlarında dinleyici yok. İzole QA veritabanı ve yerel loglar .local-backups altında git dışında korundu.

## Sonraki teslim güncellemesi — #364

Yukarıdaki #344/#361 kayıtları önceki aşamanın kanıtıdır. #364 daha sonraki bu oturumda ayrıca tamamlandı; [bağımlılık ve Gantt test kaydı](dependencies/README.md) güncel sonuçları içerir. #351 uygulanmadı.

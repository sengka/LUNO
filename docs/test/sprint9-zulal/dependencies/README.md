# #364 — Görev bağımlılıkları ve Gantt okları

13 Aralık 2026. #364, US-047 (#57), FR-040; sözleşme v1.9 / 6.12 ve 7.3. Görev/story açıklamaları ve yorumları incelendi (yorum yok); gorev-bagimliliklari.png mockup'ı ve hazır backend bağımlılık servisi okundu.

## Önceki çalışma korundu

Git başlangıçta temizdi; develop 7f0a5d7 ile zaten günceldi. #344/#361 commitleri değiştirilmedi. PR #397 açık ve taslaktı; bu teslim aynı PR'ın kapsamına eklenecek. #351 uygulanmadı. Backend bağımlılık kuralları yeniden yazılmadı.

## Uygulama

- Görev detayında mevcut bağımlılıklar ad/numara ve detay bağlantısıyla gösterilir; yüklenme/hata/tekrar deneme vardır.
- Yalnız yönetici ekleme/kaldırma düğmelerini görür. Proje üyeliğini backend denetler. Ekip üyesi salt okunur görüntüler.
- Adaylar aynı projenin gerçek /tasks API'sinden 10'luk sayfalarla ve 300 ms aramayla alınır. Alt görev seçimi için ana görevden alt görev listesine geçilebilir. Kendisi ve zaten bağlı görevler seçilemez; tekrar isteği backend'de idempotenttir (201/204).
- Ekleme POST /tasks/:id/dependencies, kaldırma DELETE /tasks/:id/dependencies/:id kullanır. CIRCULAR_DEPENDENCY, DIFFERENT_PROJECT, 403 ve 404 Türkçe açıklanır. Döngü kuralı yalnız backend'dedir.
- Başarılı mutasyon sonrası görev detayı önbelleği güncellenir; görev/Gantt sorguları geçersiz kılınıp yenilenir.
- Frappe dependencies, gerçek depends_on öncül kimlikleriyle beslenir: A, B'yi bekliyorsa B → A. Tekrarlı/kendine/görünüm dışı referanslar çizime verilmez. Tarihsiz/geçersiz/ters tarihli görevler çizilmez. Gizli/tarihsiz öncül kimlikleri erişilebilir görev tablosunda bağlantı olarak kalır.

## İzole ortam ve gerçek tarayıcı

Geliştirme veritabanı ve .env korunmuştur; migration/seed/reset yok; LUNO-api-test'e dokunulmadı. Yeni .local-backups/qa-364-20261213-v2.db kullanıldı. İlk fixture denemesi ORM nesnesi yaşam süresi hatasıyla rollback oldu; dosya silinmedi/sıfırlanmadı, düzeltilmiş fixture yeni v2 dosyasında oluşturuldu. qa_fixture.py mevcut dosyada çalışmayı reddeder. Bilinen demo şifresi yalnız izole test hesapları içindir; gerçek kimlik bilgisi/token içermez.

Fixture: 3 kullanıcı, 1 proje, 17 görev. #1 Ön tasarım, #2 Arayüz, #3 API entegrasyonu, #4 tarihsiz öncül, #5 alt görev; diğerleri sayfalama seçenekleridir. Başlangıçta #2 → #5 ve #3 → #2/#4 bekleme ilişkileri vardır.

Gerçek tarayıcı kontrolleri:

1. Yöneticiyle Gantt açıldı: SVG okları 5 → 2 ve 2 → 3. Tarihsiz #4 çubuğu/oku yok; #3 satırında #4 bağlantısı var.
2. #2 detayında Ön tasarım arandı; radyo Space, ekleme düğmesi Enter ile gerçek bağımlılık eklendi (klavye). Zaten bağlı seçenek devre dışı oldu.
3. Projeye dönünce sayfa yenilemeden 1 → 2 oku eklendi; SVG data-from/data-to = 1/2 olarak doğrulandı. Ardından sayfa yenilendi, aynı üç ok kalıcı olarak geldi: 1/2, 5/2, 2/3.
4. #1'in #3'ü beklemesi istendi. Zincir döngüsü backend tarafından reddedildi; anlaşılır döngü hatası gösterildi, ilişki eklenmedi.
5. 390×844 mobil detay ve hata görünümü incelendi. Mobil Gantt'ta Alt görevleri göster kapatılınca 5 → 2 oku kaldırıldı; 1 → 2 ve 2 → 3 kaldı.
6. Mobilde #2 → #1 bağımlılığı kaldırıldı. Gantt'a dönüşte 1 → 2 oku kayboldu. Yenileme sonrasında da yalnız 5 → 2 ve 2 → 3 geldi.
7. Adayların ikinci sayfasına geçildi; #2 (bu görev) seçilemez. #1 alt görevlerine girildi; #5 (zaten bağlı) seçilemez. Böylece ana/alt görev ve sayfalama akışları denendi.
8. Ekip üyesiyle #2 detayı açıldı; #5 bağlantısı görüldü, ekleme/kaldırma düğmesi sayıları sıfırdı. Kullanıcı Gantt ekranına da erişebildi.

Ek gerçek API kontrolleri api-checks.json içindedir: kaldırma sonrası depends_on=[5]; Gantt kimlikleri 1/5/2/3; tarihsiz referans korunur; aynı bağımlılığı tekrar ekleme 201 ve tek kayıt; olmayan bağlantıyı kaldırma 204; kendine bağımlılık 400; ekip üyesi ve proje dışı yönetici mutasyonları 403.

## Otomatik testler

- npm --prefix frontend test: 55 başarılı, 11 dosya. #344/#361 regresyonları korunur. Yeni testler: kendisi/tekrar seçimi, ekleme/kaldırma ve Gantt önbelleği, döngü/proje/yetki/404 hataları, salt okunur üye; gerçek Frappe SVG ok yönü ve gizli/eksik hedefler; geçersiz/tarihsiz/ters tarih aralığı.
- Backend test_task_dependencies.py: 19 başarılı; 2 mevcut deprecation uyarısı. Ayrı in-memory SQLite kullanır. Doğrudan/dolaylı döngü, diamond, farklı proje, tekrar, alt görev, yetki, silme ve Gantt API alanları dahil.
- Build ve lint başarılı. Mevcut >500 kB paket uyarısı ve button/badge/tabs Fast Refresh uyarıları (3) sürüyor.
- git diff --check başarılı. Son CI sonucu PR açıklamasında takip edilir.

## Görseller

[Eklenen bağımlılık](detail-added.jpg), [Gantt ve oklar](gantt-added.jpg), [gerçek döngü hatası](cycle-error.jpg), [mobil detay](detail-mobile.jpg), [mobil Gantt / gizlenen alt görev](gantt-mobile.jpg), [üye salt okunur görünüm](member-readonly.jpg).

#364 kapsamında kalan API engeli görülmedi. #397'nin önceki tarayıcı rapor dosyasının diske kaydedildiği hedefe ilişkin eksik kontrolü bu çalışmada yeniden denenmedi; tamamlanmış sayılmadı. PR taslak kalır; görevler kapatılmaz ve merge yapılmaz.

## Ne değişti?

İlgili: #344 (US-034 / #44), #361 (US-039 / #49). Yalnız bu iki frontend kapsamı uygulandı. Görevler kapatılmıyor; PR taslak kalacak.

- Görev alanında gerçek sunucu araması ve birleşik kişi/durum/öncelik/etiket/sprint filtreleri; 300 ms debounce, iptal sinyali, ayrı sorgu anahtarları, sayfalama, temizleme, boş/hata/tekrar deneme.
- URL filtre/sayfa bilgisi detaydan tarayıcı geri dönüşünde korunur. Filtreli sonuçlar sayfalı kart listesidir; temizleme ile mevcut sürükle-bırak Kanban'a dönülür. Kanban sıralaması ve risk ekranı korunur.
- Mevcut kişi ve dönem raporlarına PDF/Excel düğmeleri: sprint_id veya period/date gerçek 10.4 API'sine gönderilir. Yönetici/proje üyeliği denetimi ve ortak JWT istemcisi kullanılır.
- Tekrar tıklama engeli, anlaşılır hata, doğru ad/uzantı, MIME ve dosya imzası doğrulaması; JSON hata dosya olarak indirilmez, geçici URL temizlenir.
- #351/#364 uygulanmadı. #351 için #350 modeli hazır fakat GET/PATCH /notifications/preferences yok. #364 için #363 bağımlılık API'si develop'ta hazır.

## Hangi issue'yu kapatıyor?

Referans: #344, #361. Otomatik kapanış ifadesi kullanılmadı; merge yapılmayacak.

## Değişiklik türü

- [x] feat (yeni özellik)
- [x] test
- [x] docs (doküman)

## Nasıl test edildi?

- 47 frontend testi (10 dosya), build, lint, git diff --check başarılı. Mevcut paket boyutu ve 3 Fast Refresh uyarısı var.
- İzole backend testleri: test_task_search_filters.py, test_report_exports.py, test_kanban_ordering.py: 39 başarılı (3 mevcut deprecation uyarısı).
- Gerçek tarayıcı: masaüstü birleşik filtreler, 15 sonucun 12+3 sayfalanması, temizleme, boş sonuç, görev detayı; 390×844 mobil arama/etiket ve rapor düğmeleri.
- Gerçek Kanban klavye taşıması TODO → IN_PROGRESS; risk güncellendi. Ekip üyesi araması başarılı, rapor rotası yetki ekranıyla engellendi.
- Gerçek backend kesintisi ile arama hatası ve yeniden başlatma sonrası Tekrar dene doğrulandı. Detaydan geri dönüşte URL filtresi ve 2. sayfa korundu.
- Gerçek API'den MEMBERS+sprint_id=1 ve PERIOD+DAILY+2026-12-13 için PDF/XLSX indirildi. Excel openpyxl ile açılıp hücreler doğrulandı; PDF pypdf ile açıldı, Poppler render'ları incelendi. Günlük rapor: 17 oluşturulan, 1 tamamlanan; dönem dışı kayıt dışlandı.
- Ekip üyesi ve proje dışı yönetici export API'sinde 403 aldı.
- **Eksik kontrol:** Tarayıcı düğmeleri gerçek API'yi doğru filtrelerle çağırdı ve hata göstermedi; ancak tarayıcı aracının download olayı yanıt vermedi. Tarayıcı üzerinden diske kaydetme hedefi doğrulanamadı. Ayrı API indirmesi/dosya açma kontrolleri bunun yerine tarayıcı başarısı olarak sunulmaz. İndirme yüklenme/hata/tekrar tıklama ve URL temizliği otomatik testlerle doğrulandı.
- Geliştirme veritabanı ve .env korundu; migration gerekmedi; seed/reset yok; LUNO-api-test'e dokunulmadı. Mutasyonlar yalnız ayrı QA SQLite dosyasında.
- Yalnız bu oturumun LUNO sunucuları ve test sekmeleri kapatıldı. 5173/8000 dinleyicisi yok.
- CI: son commit sonucu bekleniyor.

[Detaylı test kaydı ve PDF/XLSX örnekleri](https://github.com/sengka/LUNO/blob/zulal/docs/test/sprint9-zulal/README.md)

## Ekran görüntüsü

<details><summary>Birleşik arama</summary>

![Birleşik arama](https://raw.githubusercontent.com/sengka/LUNO/zulal/docs/test/sprint9-zulal/search-desktop.jpg)

</details>

<details><summary>İkinci sayfa</summary>

![İkinci sayfa](https://raw.githubusercontent.com/sengka/LUNO/zulal/docs/test/sprint9-zulal/search-page2.jpg)

</details>

<details><summary>Görev detayı</summary>

![Görev detayı](https://raw.githubusercontent.com/sengka/LUNO/zulal/docs/test/sprint9-zulal/search-detail.jpg)

</details>

<details><summary>Boş sonuç</summary>

![Boş sonuç](https://raw.githubusercontent.com/sengka/LUNO/zulal/docs/test/sprint9-zulal/search-empty.jpg)

</details>

<details><summary>Mobil arama</summary>

![Mobil arama](https://raw.githubusercontent.com/sengka/LUNO/zulal/docs/test/sprint9-zulal/search-mobile.jpg)

</details>

<details><summary>Gerçek hata</summary>

![Gerçek hata](https://raw.githubusercontent.com/sengka/LUNO/zulal/docs/test/sprint9-zulal/search-error.jpg)

</details>

<details><summary>Kanban taşıma</summary>

![Kanban taşıma](https://raw.githubusercontent.com/sengka/LUNO/zulal/docs/test/sprint9-zulal/kanban-after-search.jpg)

</details>

<details><summary>Rapor masaüstü</summary>

![Rapor masaüstü](https://raw.githubusercontent.com/sengka/LUNO/zulal/docs/test/sprint9-zulal/reports-desktop.jpg)

</details>

<details><summary>Mobil rapor</summary>

![Mobil rapor](https://raw.githubusercontent.com/sengka/LUNO/zulal/docs/test/sprint9-zulal/reports-mobile.jpg)

</details>

<details><summary>Üye yetki engeli</summary>

![Üye yetki engeli](https://raw.githubusercontent.com/sengka/LUNO/zulal/docs/test/sprint9-zulal/reports-member-denied.jpg)

</details>

## Kontrol listesi

- [x] Branch'im develop'taki son değişikliklerle güncel
- [x] Commit mesajlarım kurala uygun
- [x] Gizli bilgi (.env, API anahtarı) eklemedim
- [ ] Board'daki kartı güncelledim (bu aşamada görevler kapatılmadı)


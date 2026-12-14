# US-022 Dashboard ve Proje İlerlemesi: Kabul Test Raporu

- **User story:** #32 (US-022)
- **Görev:** #238
- **Gereksinimler:** FR-060, FR-061
- **Test eden:** GizemTangel
- **Test hesapları:** gizem@ornek.com, sena@ornek.com, can@ornek.com

## Sonuç özeti

| # | Kriter | Senaryo | Beklenen | Gözlenen | Sonuç |
|---|--------|---------|----------|----------|-------|
| 1 | FR-060 | Gizem ile giriş, Kontrol Paneli | Görev durumları, yaklaşan teslimler, okunmamış bildirimler ve projeler özetlenir | Dört görev durum kartı (Yapılacak 3, Devam eden 0, İnceleme ve test 0, Tamamlanan 1), okunmamış bildirim 1, yaklaşan teslimler (3 adet), Projelerim (3 proje) görünüyor | Geçti |
| 2 | FR-060 | Zil rozeti ile dashboard bildirim sayısı | Aynı sayı | Gizem: 1 = 1, Can: 0 = 0 | Geçti |
| 3 | FR-061 | Mobil Uygulama: Kanban'da elle hesap | Done ÷ toplam × 100 = ekrandaki yüzde | 4 / 12 × 100 = %33,3. Kontrol Paneli ve proje detayında %33,3 | Geçti |
| 4 | Yeni kullanıcı | Can (projesiz) ile giriş, Kontrol Paneli | Çökme yok, boş durum veya sıfır değerler | Çökme yok. Kartlar 0, bildirim 0, "Yaklaşan teslim bulunmuyor.", "Henüz üyesi olduğun proje yok." | Geçti |

**Genel sonuç: US-022 kabul kriterleri (FR-060, FR-061) karşılandı.**

## Detaylar

### FR-060: Dashboard özeti (Gizem)

- Görev durum kartları: Yapılacak 3, Devam eden 0, İnceleme ve test 0, Tamamlanan 1.
- Okunmamış bildirimler: 1 (zil rozeti de 1).
- Yaklaşan teslimler: Takvim kütüphanesi denemesi (2026-10-28), Test planı (2026-10-29), Ana sayfa tasarımı (2026-10-30).
- Projelerim: Mobil Uygulama %33,3, Kurumsal Web Sitesi %0, Kabul Testi Projesi (düzenlendi) %0.

### FR-061: Proje ilerleme yüzdesi (Mobil Uygulama)

- Kanban sütunları: To Do 6, In Progress 1, Review & Testing 1, Done 4 (toplam 12 ana görev).
- Elle hesap: 4 ÷ 12 × 100 = %33,3. Ekrandaki değerle aynı.
- "Giriş ekranı" kartında 1/3 alt görev var. Yüzde ana görevler üzerinden hesaplanıyor, alt görevler toplama girmiyor.
- Test sırasında yüzde, önceki gözlemdeki %16,7'den (1/6) %33,3'e (4/12) değişmiş olarak görüldü. Her iki durumda da ekrandaki yüzde o anki Kanban verisiyle tutarlıdır.

### Yeni kullanıcı (Can)

- Kontrol Paneli çökmeden açılıyor, sıfır değerler ve boş durum mesajları görünüyor.

## Gözlem (kabul sonucunu etkilemez)

- Can'ın Kontrol Paneli'nde "Bugün görevleri" bölümünde "Bugün görevleri servisi kullanılamıyor" hatası görüldü. Bu bölüm US-022 kriterleri kapsamında değildir, bilgi amaçlı not edilmiştir.

## Ekran görüntüleri

### Gizem Kontrol Paneli
![Gizem Kontrol Paneli](kanitlar/us-022/gizem-dashboard.png)

### Mobil Uygulama Kanban ve genel ilerleme
![Mobil Uygulama Kanban](kanitlar/us-022/mobil-uygulama-kanban.png)

### Can Kontrol Paneli (projesiz kullanıcı)
![Can Kontrol Paneli](kanitlar/us-022/can-bos-dashboard.png)

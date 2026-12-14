# US-021 Uygulama içi bildirimler kabul testi

**Issue:** #235 (parent: #31) · **Gereksinimler:** FR-051, FR-052
**Test eden:** Gizem Tangel · **Ortam:** develop, yerel kurulum
**Hesaplar:** Sena Gül Kara (YONETICI), Gizem Tangel (EKIP_UYESI)

## Sonuçlar

| # | Kabul kriteri | Senaryo | Beklenen | Gerçekleşen | Sonuç |
|---|---|---|---|---|---|
| 1 | FR-052 | Sena "Test planı" görevini Gizem'e atadı | Atanan kullanıcıya bildirim gösterilir | Gizem'in zilinde rozet çıktı, "Sena Gül Kara size 'Test planı' görevini atadı." listelendi | Geçti |
| 2 | FR-051 | Sena görevine yorum yazdı | İlgili kullanıcıya bildirim gösterilir | "Sena Gül Kara, 'Test planı' görevine yorum yazdı." bildirimi geldi | Geçti |
| 3 | FR-051 | Teslim tarihi ve onay olayları | Bildirim gösterilir | Arayüzden tetiklenmedi, API otomatik testlerinde kapsanıyor | Gözlemlenemedi |
| 4 | FR-051 | "Tümünü okundu işaretle" | Tüm bildirimler okundu olur | Mesaj çıktı, Okunmamış (0) oldu | Geçti |

## Notlar

- Zilde okunmamış sayısı rozetle, açılır listede son bildirimler gösteriliyor.
- /bildirimler sayfasında Tümü ve Okunmamış sekmeleri var.

## Kanıtlar

![Zil ve okunmamış bildirimler](kanitlar/us-021/zil-okunmamis.png)
![Tümünü okundu sonrası](kanitlar/us-021/tumunu-okundu.png)

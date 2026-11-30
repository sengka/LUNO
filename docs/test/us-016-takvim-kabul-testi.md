# US-016 — Takvim görünümü kabul testi

30 Kasım 2026 · [US-016 (#26)](https://github.com/sengka/LUNO/issues/26) · FR-044 · [QA #261](https://github.com/sengka/LUNO/issues/261)

| Senaryo | Beklenen ve gözlenen sonuç |
| --- | --- |
| Proje üyesi görünür tarih aralığını sorgular | API 200 döndürdü. Başlangıç ve teslim tarihleri korundu. Aralıkla kesişen ve tek tarihi olan görevler dahil edildi. Tarihsiz, aralık dışındaki ve başka projedeki görevler listelenmedi. |
| Takvim görev aralığını çizer | Tarih eşleme testi teslim gününü aralığa dahil etti. Tek tarihli görev bir gün gösterildi. Ay, yıl ve artık gün geçişleri doğrulandı. |
| Ekip üyesi Ay ve Hafta görünümlerini kullanır | FullCalendar Türkçe görünümleri ve Pazartesi başlangıcını gösterdi. Etkinlik tıklanınca ilgili görev açıldı. |
| Hatalı aralık, yetkisiz erişim veya olmayan proje | API senaryoları beklenen hata durumlarını döndürdü. Ön yüzde boş veri, erişim reddi ve yeniden deneme kontrolleri geçti. |

Backend takvim kontrolleri 5/5 geçti. Ön yüz kontrolleri gerçek FullCalendar bileşeniyle jsdom ortamında çalıştırıldı. Tarayıcıdaki görsel yerleşim bu koşuda ölçülmedi. FR-044 otomatik kabul kontrollerini geçti.

```text
backend: python -m pytest -q tests/test_tasks.py -k calendar
frontend: npm test
```

Mevcut ortak rapor [US-016 / US-017](us-016-us-017-takvim-gantt.md).

# US-037 Yorum bildirimi kabul testi

**Issue:** #296 (parent: #47) · **Gereksinim:** FR-054
**Test eden:** Gizem Tangel · **Ortam:** develop, yerel kurulum
**Hesaplar:** Sena Gül Kara (YONETICI), Gizem Tangel (EKIP_UYESI)

## Sonuçlar

| # | Kabul kriteri | Senaryo | Beklenen | Gerçekleşen | Sonuç |
|---|---|---|---|---|---|
| 1 | FR-054 | Sena, "Takvim kütüphanesi denemesi" görevine yorum yazdı | İlgili kullanıcıya (Gizem) bildirim gelir | Gizem'in zilinde yorum bildirimi göründü | Geçti |
| 2 | FR-054 | Gizem aynı göreve yanıt yazdı | Yorum zincirine dahil kullanıcıya (Sena) bildirim gelir | Sena'nın zilinde yorum bildirimi göründü | Geçti |
| 3 | FR-054 | Yorumu yazan kişinin kendi bildirimi | Kendi yorumu için bildirim gelmez | Her iki listede yalnızca karşı tarafın yorumu göründü | Geçti |


## Notlar

- Görev: "Takvim kütüphanesi denemesi" (Mobil Uygulama).
- Bildirim metni: "<Yazan>, '<Görev>' görevine yorum yazdı."

## Kanıtlar

![Gizem'in bildirimi](kanitlar/us-037/gizem-bildirim.png)
![Sena'nın zincir bildirimi](kanitlar/us-037/sena-bildirim.png)

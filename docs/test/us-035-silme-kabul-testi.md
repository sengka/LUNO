# US-035 — Doküman silme kabul testi

30 Kasım 2026 · [US-035 (#45)](https://github.com/sengka/LUNO/issues/45) · FR-049 · [QA #261](https://github.com/sengka/LUNO/issues/261)

| Senaryo | Beklenen ve gözlenen sonuç |
| --- | --- |
| Yükleyen kişi veya yönetici Vazgeç düğmesine basar | Silme isteği gönderilmedi ve silme sonrası liste güncellemesi tetiklenmedi. |
| Yükleyen kişi veya yönetici onay verir | Ön yüz doğru dosya kimliğiyle bir silme isteği gönderdi ve başarı bildirimi sonrasında listeyi güncelleyen geri çağrıyı çalıştırdı. API iki rol için de 204 döndürdü. |
| Proje üyesi başkasının dosyasını silmeye çalışır | Arayüz silme düğmesini göstermedi. API 403 döndürdü ve kayıt korundu. |
| Proje dışı kullanıcı silmeye çalışır veya dosya yoktur | API sırasıyla 403 ve 404 döndürdü. |
| Silinen dosyaya tekrar erişilir | Veritabanı kaydı ve depolanan içerik kaldırıldı. Sonraki indirme 404 döndürdü. Dosya yorumları silindi, görev yorumları korundu. |

Silme API testleri ve üç arayüz kabul senaryosu geçti. API testleri izole yerel depolamada, ön yüz testleri jsdom ortamında çalıştırıldı. FR-049 otomatik kabul kontrollerini geçti.

```text
backend: python -m pytest -q tests/test_files.py -k delete
frontend: npm test
```

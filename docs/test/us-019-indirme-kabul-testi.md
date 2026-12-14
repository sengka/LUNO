# US-019 — Doküman indirme kabul testi

30 Kasım 2026 · [US-019 (#29)](https://github.com/sengka/LUNO/issues/29) · FR-048 · [QA #261](https://github.com/sengka/LUNO/issues/261)

| Senaryo | Beklenen ve gözlenen sonuç |
| --- | --- |
| Proje üyesi, başka bir üyenin yüklediği dokümanı indirir | API 200 döndürdü. İndirilen baytlar yüklenen dosyayla aynıydı. MIME türü ve Türkçe karakterli orijinal dosya adı korundu. |
| Projeye üye olmayan kullanıcı indirmeyi dener | 403 ve `PROJECT_ACCESS_DENIED` döndü. |
| Olmayan dosya istenir | 404 ve `FILE_NOT_FOUND` döndü. |
| Ekip üyesi dosya satırındaki indirme düğmesine basar | Arayüz seçilen dosya için indirme çağrısını bir kez yaptı. |

Üç indirme API testi ve bir arayüz testi geçti. API testi izole yerel depolamada dosya içeriğini doğruladı. Arayüz testi jsdom ortamında indirme çağrısını gözlemledi. FR-048 otomatik kabul kontrollerini geçti.

```text
backend: python -m pytest -q tests/test_files.py -k download
frontend: npm test
```

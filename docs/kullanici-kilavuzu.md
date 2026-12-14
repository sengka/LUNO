# LUNO Kullanıcı Kılavuzu

Bu kısa kılavuz, LUNO'da proje ve görevlerle çalışmanın temel adımlarını gösterir. Yerel kurulum için önce [README'deki Docker Compose adımlarını](../README.md#docker-compose-ile-çalıştırma) tamamlayın. Giriş yaptıktan sonra kullanıcının rolüne ve üyesi olduğu projelere göre sayfalar görünür.

> Aşağıdaki ekran görüntüleri test ortamındaki örnek hesaplardan alınmıştır. İsimler ve görevler örnek veridir.

## 1. Giriş ve kontrol paneli

Uygulamayı açın ve ekip yöneticinizin verdiği hesapla giriş yapın. Kontrol Paneli; görev durumlarının sayılarını, yaklaşan teslimleri, projelerinizi ve varsa bugün öncelik vermeniz gereken görevleri gösterir. Sol menüden **Projeler** sayfasına geçebilirsiniz.

![Giriş sonrası kontrol paneli örneği](test/kanitlar/us-022/gizem-dashboard.png)

Yerel veritabanına örnek hesap ve proje eklemek için README'deki `python -m app.seed` adımını kullanabilirsiniz. Seed parolası yalnızca yerel demo içindir; canlı ortamda seed çalıştırmayın.

## 2. Proje bulma veya oluşturma

**Projeler** sayfasında üyesi olduğunuz projeleri görürsünüz. Bir proje kartına tıklayarak detayına gidin. **Yeni proje** ile siz de proje oluşturabilirsiniz; oluşturduğunuz projenin yöneticisi olursunuz. Rolünüz projeye göre değişir: kendi projenizde yönetici, eklendiğiniz başka bir projede ekip üyesi olabilirsiniz. Projedeki rolünüzü **Proje üyeleri** tablosundaki **Proje rolü** sütununda görebilirsiniz.

![Proje listesi ve yeni proje düğmesi](test/kanitlar/us-007/sena-proje-listesi.png)

Proje içinde **Kanban**, **Takvim**, **Gantt** ve **Sprintler** sekmeleri bulunur. Projenin yöneticisi proje ayarlarını değiştirebilir. Proje ve görevler üzerinde yapabileceğiniz işlemler rolünüze ve erişim izinlerinize bağlıdır.

## 3. Görev oluşturma ve ilerletme

1. Proje detayında **Yeni görev** düğmesine tıklayın.
2. Görev başlığını girin; gerekiyorsa açıklama, sorumlu kişi, öncelik ve teslim tarihi ekleyin.
3. Kaydedilen kartı Kanban panosunda **To Do**, **In Progress**, **Review & Testing** ve **Done** sütunlarında takip edin.
4. Yetkiniz varsa kartı sürükleyerek başka duruma taşıyın veya karta tıklayıp ayrıntılarını açın.

![Proje Kanban panosu ve görev kartları](test/kanitlar/us-022/mobil-uygulama-kanban.png)

Görev ayrıntılarında yorum ekleyebilir, izin verilen dosyaları yükleyebilir ve kartı güncelleyebilirsiniz. Görevde teslim tarihi varsa yaklaşan teslim ve risk bilgileri de ilgili görünümlerde yer alabilir.

## 4. Takvim, raporlar ve bildirimler

- Proje içindeki **Takvim** ve **Gantt** sekmeleri görev tarihlerini farklı biçimlerde gösterir.
- Projenin yöneticisiyseniz proje detayındaki **Proje raporları** bağlantısından ilerleme raporlarını görüntüleyebilirsiniz.
- Üst menüdeki zil simgesi bildirimleri açar. Kontrol Paneli'ndeki **Bugün ne yapmalıyım?** alanı size atanmış ve teslimi yaklaşan ya da geçmiş görevleri öne çıkarır.

Bir görünüm boşsa, seçili projede veya kullanıcı hesabında o görünüm için gösterilecek kayıt olmayabilir. Bir hata mesajı görürseniz önce **Tekrar dene** düğmesini kullanın; sürerse proje yöneticisine ekran görüntüsüyle bildirin.

## Sorun giderme

- Uygulama açılmıyorsa Docker servislerinin çalıştığını kontrol edin: `docker compose ps`.
- API veya veri yüklenmiyorsa README'deki [sık karşılaşılan sorunlar](../README.md#sık-karşılaşılan-sorunlar) bölümüne bakın.
- Erişim reddi alıyorsanız doğru kullanıcı hesabıyla giriş yaptığınızı ve projeye üye olduğunuzu doğrulayın; gerekirse proje yöneticinize ulaşın.

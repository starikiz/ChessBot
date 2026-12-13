# GaziHamle ♟️

Lichess'te oynayan bir satranç botu. Hamleleri Hugging Face'te çalışan Stockfish 17.1 + Maia-2 ile hesaplar, Render üzerinde Docker ile çalışır.

## Nasıl oynar?

Her hamlede sırayla şunları dener, ilk sonuç veren kullanılır:

1. **Açılış kitabı**: İlk 16 yarım hamlede Lichess usta oyunları veritabanından popüler hamleler seçer.
2. **Oyun sonu tabloları**: Tahtada 7 veya daha az taş kalınca Lichess'in oyun sonu tablolarından kesin doğru hamleyi alır.
3. **Hugging Face Stockfish (asıl güç)**: `hf-space/` klasöründeki servis, gizli bir Hugging Face Space'te 2 çekirdekle Stockfish 17.1 çalıştırır. Düşünme süresi: kalan sürenin 1/40'ı + hamle başı ek sürenin %80'i, en fazla 5 saniye.
4. **stockfish.online**: Stockfish, derinlik en fazla 15.
5. **Lichess bulut analizi**: Önceden hesaplanmış pozisyonlar.
6. **Sunucu içi Stockfish**: Render'a Dockerfile ile kurulan Stockfish. Aynı düşünme süresiyle ama düşük işlemciyle çalışır.
7. **Basit yedek motor**: Hiçbiri çalışmazsa süreden kaybetmemek için.

Cevap vermeyen servis bir süre devre dışı bırakılır, böylece her hamlede beklenmez. Süre 30 saniyenin altına inince 4. ve 5. adımlar atlanır, doğrudan sunucu içi Stockfish kullanılır.

Botlarla aynı anda tek maç oynanır: bir maç sürerken botlardan gelen davetler "sonra" diye reddedilir (insanların davetleri `MAX_GAMES`'e kadar kabul edilir).

### Oyun tarzı: Maia + Stockfish

Hugging Face servisi Stockfish'in yanında **Maia-2**'yi de çalıştırır. Maia, Lichess'teki insan oyunlarıyla eğitilmiş bir modeldir ve belirli seviyedeki bir insanın oynayacağı hamleyi tahmin eder. Bot her oyunun başında rakibe göre tarzını seçer:

| Rakip | Mod | Hata eşiği |
|---|---|---|
| Bot, puanlı | Stockfish ana: en iyiye 0,3 piyondan yakın hamleler arasından Maia'nın en insansı bulduğu | 0,3 piyon |
| Bot, puansız | Maia en üst seviye, Stockfish büyük hataları eler | 2 piyon |
| İnsan, 2000 ve altı | Maia (rakibin puanı + 200, en az 1100), Stockfish büyük hataları eler | 2 piyon |
| İnsan, 2000-2800 | Maia en üst seviye | 1 piyon |
| İnsan, 2800 üstü | Stockfish ana, Maia üslup | 0,3 piyon |

Maia modunda açılış kitabı kullanılmaz (Maia açılışları zaten insan gibi oynar). Oyun sonu tabloları her modda kullanılır. Maia-2'nin en üst seviyesi "2000 ve üstü" tek grup olduğu için 2200 bu grubu kullanır.

### Gambitler

İnsanlara ve puansız bot maçlarında her oyunun başında **%50 ihtimalle** gambit repertuvarı açılır (puanlı bot maçlarında kapalı). İlk 12 hamlede pozisyon kitapta varsa gambit hamlesi oynanır, sonra normal Maia + Stockfish oyunu devam eder. Sunucu içi Stockfish, kitaptaki hamle en iyiden 2 piyondan fazla kaybettiriyorsa kitaptan çıkar.

- **Beyaz:** Kral Gambiti, Evans Gambiti, Danimarka Gambiti, Smith-Morra Gambiti
- **Siyah:** Albin Karşı Gambiti, Budapeşte Gambiti, Benko Gambiti; Kral Gambiti'ne karşı kabul (2...exf4 3.Nf3 g5) ya da Falkbeer (2...d5)

Kitap: `ghbot/gambits.py`. Ayarlar: `USE_GAMBITS` (`true`), `GAMBIT_CHANCE` (`50`), `GAMBIT_ALWAYS_VS` (virgülle ayrılmış Lichess kullanıcıları; bunlara karşı gambit her zaman açık, puanlı bot maçlarında bile).

### Rakibe özel yavaş yavaş güçlenme

İnsanlara karşı (Maia modunda, rakip ≤ 2000) bot, o kişiyle Lichess'te daha önce oynadığı
oyunlara bakar: her kayıp için Maia seviyesi **+50**, her beraberlik için **+25** artar, en fazla
**+300**. Kazanmak seviyeyi düşürmez. Geçmiş Lichess kayıtlarından hesaplandığı için Render
yeniden başlasa da kaybolmaz. Logda görünür: `insan 1500, gecmis 0G 1B 2M -> +125`.

### Otomatik bot maçları

Bot boştayken dakikada bir kontrol eder ve çevrimiçi bir bota **puanlı** davet gönderir (aynı bota en fazla saatte bir). Oyun sürerken davet göndermez; insanların davetleri için yer kalır.

- **Tempo:** genelde **3+2**, davetlerin **%20'si 10+5** (yavaş tempoya uygun bot yoksa 3+2'ye döner).
- **Rakip seçimi:** puanı kendisinden en fazla 300 düşük, en fazla 100 yüksek botlar; kendi puanının **150 altına** en yakın olanlar tercih edilir (biraz daha zayıf rakipler, daha çok galibiyet).
- **Düşünme süresi:** puanlı bot maçlarında hamle başına en fazla **8 sn** (3+2), yavaş tempoda en fazla **15 sn**. Süre azaldıkça otomatik kısalır (kalan sürenin 1/30'u + artış, en fazla kalan sürenin 1/4'ü).

## Sohbet ve teklifler

- **Oyun başı / sonu:** Rastgele esprili bir selam atar. Oyun sonunda kazanma, kaybetme, beraberlik veya iptale göre ayrı bir mesaj yazar.
- **Hamle yorumları:** Pozisyonun puanı bir hamlede 2 piyon değerinden fazla değişirse rakibin hatasına, iyi hamlesine ya da kendi hatasına yorum yapar. Fedakârlık yaptığında övünür, zorlayıcı mat bulduğunda duyurur. Sohbeti boğmamak için oyunda en fazla 4 yorum yapar ve iki yorum arasında en az 5 hamle bekler.
- **Beraberlik ve geri alma:** Rakip beraberlik ya da hamle geri alma teklif ederse önce sohbete bir şey yazar, sonra kabul eder.

Tüm mesajlar `ghbot/messages.py` dosyasında; istediğiniz gibi değiştirebilirsiniz.

## 1. Lichess bot hesabı oluşturma

1. Lichess'te **yeni ve hiç oyun oynanmamış** bir hesap açın (ör. `GaziHamle`).
2. Bu hesapla giriş yapıp https://lichess.org/account/oauth/token/create adresinden token oluşturun. **`bot:play`** iznini işaretleyin. Token `lip_...` ile başlar.
3. Hesabı BOT hesabına çevirin (**geri alınamaz**):
   ```bash
   pip install requests
   LICHESS_TOKEN=lip_xxx python upgrade_to_bot.py
   ```
   `200 {"ok":true}` görmelisiniz. Alternatif:
   `curl -X POST https://lichess.org/api/bot/account/upgrade -H "Authorization: Bearer lip_xxx"`

## 2. Render'a kurulum (önerilen, kredi kartı gerekmez)

1. https://render.com adresinden GitHub hesabınızla kaydolun.
2. **New → Web Service** seçin, **starikiz/ChessBot** deposunu bağlayın, dal: `claude/gifted-carson-8pgji4`.
3. Language/Runtime: **Docker**, Instance Type: **Free**.
4. **Environment** bölümüne ekleyin:
   - `LICHESS_TOKEN` = `lip_...`
   - `HF_TOKEN` = `hf_...` (Hugging Face Space gizli olduğu için okuma izinli token; https://huggingface.co/settings/tokens)
5. **Deploy** edin. Loglarda `Bot calisiyor: GaziHamle` görünce bot hazırdır.

Render'ın ücretsiz servisi 15 dakika dışarıdan istek gelmezse uyur. Bot bunu kendisi engeller: Render'ın verdiği `RENDER_EXTERNAL_URL` adresini 10 dakikada bir ziyaret eder. Loglarda `Uyku engelleme acik` satırını görmelisiniz. Ek bir ping servisine gerek yoktur.

## 2b. kerit.cloud'a kurulum

Kerit Cloud ücretsiz planı: 256 MB RAM, 2 GB disk, uyku modu yok. Bot yaklaşık 40-60 MB RAM kullanır, rahat sığar.

**A) Panelden dosya yükleyerek (Python sunucusu):**
1. Sunucu türü olarak **Python** seçin.
2. Depodaki dosyaları yükleyin (ya da panel izin veriyorsa GitHub deposunu bağlayın): `main.py`, `requirements.txt`, `ghbot/` klasörü.
3. Başlangıç dosyası olarak **`main.py`** seçin. Panel paketleri otomatik kurmuyorsa önce `pip install -r requirements.txt` çalıştırın.
4. Token'ı verin:
   - Panelde ortam değişkeni (Environment / Variables) ekleme yeri varsa: `LICHESS_TOKEN` = `lip_...`
   - Yoksa panelin dosya yöneticisinde `main.py`'nin yanına **`.env`** adlı bir dosya oluşturup içine `LICHESS_TOKEN=lip_...` yazın. Bu dosyayı GitHub'a **yüklemeyin**, depo herkese açık.
5. Sunucuyu başlatın. Konsolda `Bot calisiyor: GaziHamle` yazısını görünce bot hazırdır.

**B) Docker destekleniyorsa:** Depoyu bağlayıp **Dockerfile** seçin, `LICHESS_TOKEN` ortam değişkenini ekleyin, port sorarsa `8080` verin.

## 3. Yerelde çalıştırma

```bash
pip install -r requirements.txt
export LICHESS_TOKEN=lip_xxx
python -m ghbot.bot
```

## Ayarlar (ortam değişkenleri)

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `LICHESS_TOKEN` | **zorunlu** | Bot hesabının token'ı |
| `USE_SFO` | `true` | stockfish.online'ı yedek olarak kullan |
| `SFO_DEPTH` | `15` | stockfish.online derinliği (en fazla 15) |
| `ENGINE_TIMEOUT` | `4` | Bir motor servisine hamle başına en fazla kaç saniye beklenir (süre azalınca kısalır) |
| `ENGINE_COOLDOWN` | `300` | Cevap vermeyen servis kaç saniye devre dışı kalır |
| `HF_ENGINE_URL` | `https://ghhg10-ghjellyfin.hf.space` | Hugging Face Stockfish servisinin adresi |
| `HF_TOKEN` | boş | Gizli Space'e erişim için Hugging Face token'ı |
| `HF_API_KEY` | boş | Space'te `API_KEY` tanımlandıysa aynı değer |
| `USE_STYLE` | `true` | Maia + Stockfish oyun tarzı (kapalıysa saf Stockfish) |
| `HUMAN_ELO_BONUS` | `200` | İnsanlara karşı Maia seviyesi = rakip puanı + bu değer |
| `USE_LEARNING` | `true` | Rakibe özel güçlenme (kayıp/beraberlikten sonra Maia seviyesi artar) |
| `LEARN_LOSS_BONUS` / `LEARN_DRAW_BONUS` / `LEARN_MAX_BONUS` | `50` / `25` / `300` | Kayıp, beraberlik başına artış ve üst sınır |
| `HUMAN_STRONG_ABOVE` / `HUMAN_STOCKFISH_ABOVE` | `2000` / `2800` | İnsan puan sınırları |
| `THRESHOLD_HIGH_CP` / `THRESHOLD_MID_CP` / `THRESHOLD_STOCKFISH_CP` | `200` / `100` / `30` | Hata eşikleri (santipiyon) |
| `THRESHOLD_HUMAN_SF_CP` | `50` | 2800 üstü insanlara karşı Stockfish modunda eşik (bot maçlarından biraz daha insansı) |
| `AUTO_CHALLENGE` | `true` | Boştayken botlara otomatik davet |
| `AUTO_CLOCK_LIMIT` / `AUTO_CLOCK_INC` | `180` / `2` | Otomatik maç temposu (saniye) |
| `AUTO_RATED` | `true` | Otomatik maçlar puanlı |
| `AUTO_RATING_RANGE` | `300` | Rakip en fazla bu kadar düşük olabilir (puan geçiciyse 2 katı) |
| `AUTO_MAX_ABOVE` / `AUTO_TARGET_BELOW` | `100` / `150` | Rakip en fazla bu kadar yüksek; tercih edilen rakip puanı = puanım − 150 |
| `AUTO_TRIES_PER_TICK` | `2` | Bir turda en fazla kaç bota davet (rakibin günlük sınırı doluysa sıradaki) |
| `AUTO_RETRY_WAIT` | `180` | Reddedilen ya da cevapsız davetten sonra bekleme (sn) |
| `AUTO_FRIENDLY_CHANCE` | `70` | Davetlerin yüzde kaçı önce daha önce kabul etmiş (bizimle oynamış) botlara gider; kalanı diğer botlara |
| `AUTO_FRIENDLY_COOLDOWN` | `21600` | Reddeden/cevapsız bırakan dost bot bu kadar süre (sn) öne alınmaz |
| `AUTO_SLOW_CHANCE` | `20` | Davetlerin yüzde kaçı yavaş tempo |
| `AUTO_SLOW_LIMIT` / `AUTO_SLOW_INC` | `600` / `5` | Yavaş tempo (saniye) |
| `BOT_RATED_THINK_MS` / `BOT_RATED_SLOW_THINK_MS` | `8000` / `15000` | Puanlı bot maçlarında hamle başına en fazla düşünme (hızlı / yavaş tempo) |
| `USE_TABLEBASE` | `true` | 7 ve daha az taşta Lichess oyun sonu tablolarını kullan |
| `USE_LOCAL_STOCKFISH` | `true` | Sunucu içi Stockfish'i kullan |
| `STOCKFISH_MAX_TIME_MS` | `5000` | Sunucu içi Stockfish'in hamle başına en fazla düşünme süresi |
| `STOCKFISH_HASH_MB` | `64` | Stockfish hafıza tablosu (MB) |
| `STOCKFISH_PATH` | otomatik | Stockfish programının yolu |
| `MAX_GAMES` | `2` | Aynı anda en fazla kaç oyun |
| `ALLOWED_SPEEDS` | `bullet,blitz,rapid,classical` | Kabul edilen tempolar |
| `ACCEPT_RATED` / `ACCEPT_CASUAL` | `true` | Puanlı / puansız davetler |
| `ACCEPT_BOTS` | `true` | Diğer botlardan davet |
| `USE_BOOK` | `true` | Açılış kitabı |
| `GREETING` / `GOODBYE` | boş | Sabit oyun başı/sonu mesajı. Boşsa `ghbot/messages.py`'den rastgele esprili mesaj seçilir (kazanma/kaybetme/beraberliğe göre) |
| `PORT` | `8080` | Sağlık kontrolü portu |
| `KEEPALIVE_URL` | Render'da otomatik | Uyumaması için botun düzenli ziyaret edeceği kendi adresi |
| `KEEPALIVE_MINUTES` | `10` | Ziyaret aralığı (dakika) |

Örnek dosya: `.env.example`

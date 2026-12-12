# GaziHamle ♟️

Lichess'te oynayan bir satranç botu. Hamleleri ücretsiz [chess-api.com](https://chess-api.com/) ve [stockfish.online](https://stockfish.online/) (Stockfish) üzerinden hesaplar, [kerit.cloud](https://kerit.cloud) üzerinde Docker ile çalışır.

## Nasıl oynar?

Her hamlede sırayla şunları dener:

1. **Açılış kitabı**: İlk 16 yarım hamlede Lichess usta oyunları veritabanından popüler hamleler seçer.
   **Oyun sonu tabloları**: Tahtada 7 veya daha az taş kalınca Lichess'in oyun sonu tablolarından kesin doğru hamleyi alır.
2. **chess-api.com**: Stockfish, derinlik 18 (ücretsiz sürümün sınırı, yaklaşık 2750 ELO). Süre azalınca derinliği otomatik düşürür.
3. **stockfish.online**: chess-api yanıt vermezse kullanılır. Stockfish, derinlik en fazla 15. Çok sık istek gelince geçici olarak engelliyor; bu olursa bot onu 60 saniye kullanmıyor.
4. **Lichess bulut analizi**: İki Stockfish servisi de yanıt vermezse kullanılır.
5. **Sunucu içi Stockfish**: Dockerfile sunucuya Stockfish kurar. Dış servislerden sonuç gelmezse hamleyi sunucudaki Stockfish hesaplar (kalan sürenin 1/40'ı + hamle başı ek sürenin %80'i, en fazla 5 saniye; 10+5'te her hamlede 5 saniye). Bot ile birlikte yaklaşık 250 MB RAM kullanır.
6. **Basit yedek motor**: Hiçbir servis çalışmazsa, süre bitip oyunu kaybetmemek için basit bir hamle seçer.

Standart satranç ve özel pozisyon oyunlarını kabul eder. Bullet, blitz, rapid ve classical tempolarda oynar, aynı anda en fazla 2 oyun açar. Bunların hepsi ayarlardan değiştirilebilir.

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
4. **Environment** bölümüne `LICHESS_TOKEN` = `lip_...` ekleyin.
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
| `ENGINE_DEPTH` | `18` | chess-api derinliği (ücretsiz en fazla 18) |
| `ENGINE_THINK_MS` | `100` | chess-api düşünme süresi, ms (ücretsiz en fazla 100) |
| `USE_SFO` | `true` | stockfish.online'ı yedek olarak kullan |
| `SFO_DEPTH` | `15` | stockfish.online derinliği (en fazla 15) |
| `ENGINE_TIMEOUT` | `4` | Bir motor servisine hamle başına en fazla kaç saniye beklenir (süre azalınca kısalır) |
| `ENGINE_COOLDOWN` | `300` | Cevap vermeyen servis kaç saniye devre dışı kalır |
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

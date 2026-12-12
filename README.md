# GaziHamle ♟️

Lichess'te oynayan bir satranç botu. Hamleleri ücretsiz [chess-api.com](https://chess-api.com/) ve [stockfish.online](https://stockfish.online/) (Stockfish) üzerinden hesaplar, [kerit.cloud](https://kerit.cloud) üzerinde Docker ile çalışır.

## Nasıl oynar?

Her hamlede sırayla şunları dener:

1. **Açılış kitabı**: İlk 16 yarım hamlede Lichess usta oyunları veritabanından popüler hamleler seçer.
2. **chess-api.com**: Stockfish, derinlik 18 (ücretsiz sürümün sınırı, yaklaşık 2750 ELO). Süre azalınca derinliği otomatik düşürür.
3. **stockfish.online**: chess-api yanıt vermezse kullanılır. Stockfish, derinlik en fazla 15. Çok sık istek gelince geçici olarak engelliyor; bu olursa bot onu 60 saniye kullanmıyor.
4. **Lichess bulut analizi**: İki Stockfish servisi de yanıt vermezse kullanılır.
5. **Yerel yedek motor**: Hiçbir servis çalışmazsa, süre bitip oyunu kaybetmemek için basit bir hamle seçer.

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

## 2. kerit.cloud'a kurulum

1. kerit.cloud'da yeni bir uygulama/servis oluşturun ve bu GitHub deposunu bağlayın.
2. Derleme yöntemi olarak **Dockerfile** seçin (depo kökünde hazır).
3. Ortam değişkenlerine (Environment Variables) en az şunu ekleyin:
   - `LICHESS_TOKEN` = `lip_...`
4. Platform bir port isterse `8080` verin. Bot bu portta basit bir sağlık kontrolü (`GHBot OK`) sunar. Platformun verdiği `PORT` değişkeni varsa onu kullanır.
5. Deploy edin. Loglarda `Bot calisiyor: GaziHamle` satırını görünce bot hazırdır.

> Bot sürekli açık kalmalıdır. Plan "uyku" moduna geçiyorsa bot davetleri kaçırır. Uygulamayı web değil worker/arka plan servisi olarak çalıştırmak daha iyidir (Docker olmayan platformlar için `Procfile` de var).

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
| `MAX_GAMES` | `2` | Aynı anda en fazla kaç oyun |
| `ALLOWED_SPEEDS` | `bullet,blitz,rapid,classical` | Kabul edilen tempolar |
| `ACCEPT_RATED` / `ACCEPT_CASUAL` | `true` | Puanlı / puansız davetler |
| `ACCEPT_BOTS` | `true` | Diğer botlardan davet |
| `USE_BOOK` | `true` | Açılış kitabı |
| `GREETING` / `GOODBYE` | boş | Sabit oyun başı/sonu mesajı. Boşsa `ghbot/messages.py`'den rastgele esprili mesaj seçilir (kazanma/kaybetme/beraberliğe göre) |
| `PORT` | `8080` | Sağlık kontrolü portu |

Örnek dosya: `.env.example`

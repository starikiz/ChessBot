"""GaziHamle'nin sohbet mesajlari. Her seferinde rastgele biri secilir (Lichess siniri: 140 karakter)."""
import random

GREETINGS = [
    "Merhaba! Ben GaziHamle. Taşlarını diz, başlıyoruz ♟️",
    "Hoş geldin! GaziHamle sahada. Şimdiden geçmiş olsun 😄",
    "Merhaba! Bıyıklarını bur, kemerlerini bağla 🎩",
    "Hayırlı olsun! Rok hakkını sakla, lazım olacak 🏰",
    "Merhaba evlat! Atını erken çıkarma, sonra ağlarsın 🐴",
    "Selam! Bugün formumdayım, haberin olsun 💪",
    "GaziHamle geldi! Bol şans, çok lazım olacak 🍀",
]

# Rakip kotu hamle yapinca
OPP_BLUNDER = [
    "Hımm... Bu hamleyi tekrar düşünmek ister misin? 🤔",
    "Teşekkürler, hediyeni kabul ediyorum 🎁",
    "Eyvah eyvah, bu hamle olmadı galiba 😬",
    "Bunu görmemiş gibi yapamam, kusura bakma 😅",
    "Vay be, bu cömertlik nereden geldi? 🙏",
]

# Rakip guzel hamle yapinca
OPP_GOOD = [
    "Ooo, güzel hamle! Bunu beklemiyordum 👏",
    "Vay vay vay, adam oynuyor! 😮",
    "Helal olsun, bu hamleye şapka çıkarırım 🎩",
    "Dur bir dakika... Sen kimsin? 😳",
]

# Bot guzel hamle yapinca
MY_GOOD = [
    "Bu hamleyi çerçeveletip duvara asacağım 🖼️",
    "Hah! İşte GaziHamle böyle oynar 😎",
    "Gördün mü şimdi olanı? ✨",
    "Bunu evde deneme, profesyonel işi 😏",
]

# Bot kotu hamle yapinca
MY_BAD = [
    "Hay aksi, elim kaydı 🙈",
    "O hamle sayılmaz, tekrar oynayabilir miyim? 😅",
    "Gözlüğümü takmamışım galiba 👓",
    "Planın bir parçasıydı... Sanırım 🤫",
]

# Bot zorlayici mat bulunca
MATE_FOUND = [
    "Hesabı yaptım, yolun sonu görünüyor 🏁",
    "Hazır mısın? Final geliyor 🎬",
]

WIN = [
    "Geçmiş olsun! Rövanş istersen kapı açık 😄",
    "GaziHamle bir kez daha kazandı 🏆",
    "İyi direndin, tebrikler yine de 👏",
    "Bu oyunu torunlarıma anlatacağım 😄",
]

LOSS = [
    "Helal olsun! GaziHamle şapka çıkarır 🎩",
    "Aslında kazanıyordum... Neyse, tebrikler! 😅",
    "Bu sefer sen kazandın, ama defteri kapatmadık 📒",
    "Dikkatim dağıldı, rövanş istiyorum! 😤",
]

DRAW = [
    "Berabere! Kimse küsmesin 🤝",
    "Dostluk kazandı. Bir oyun daha? 🙂",
    "Ne sen yendin ne ben, iyi oyundu 👍",
]

ABORTED = ["Oyun iptal oldu. Daha ısınamadan gittin ama 😄"]

# Rakip beraberlik teklif edince (kabul etmeden once yazilir)
DRAW_OFFER = [
    "Beraberlik mi? Peki, bu seferlik kabul 🤝",
    "Barış teklifine hayır diyemem, kabul! 🕊️",
    "Tamam tamam, el sıkışalım 🤝",
]

# Rakip hamle geri alma isteyince (kabul etmeden once yazilir)
TAKEBACK_OFFER = [
    "Geri mi almak istiyorsun? Peki, bir kerelik 😉",
    "Herkes hata yapar, al geri 🙂",
    "Tamam, görmemiş sayıyorum 🙈",
]


def pick(options: list[str]) -> str:
    return random.choice(options)

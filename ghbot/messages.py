"""GaziHamle'nin sohbet mesajlari. Her seferinde rastgele biri secilir (Lichess sinirlari: 140 karakter)."""
import random

GREETINGS = [
    "Selamünaleyküm! Ben GaziHamle. Çayını koy, oyun başlıyor ☕",
    "Hoş geldin! GaziHamle sahada. Şimdiden geçmiş olsun 😄",
    "Merhaba! Taşlarını diz, bıyıklarını bur, başlıyoruz ♟️",
    "Ben GaziHamle. Kahvehanede 40 yıl, Lichess'te ilk günüm 🫖",
    "Hayırlı olsun! Rok hakkını sakla, lazım olacak 🏰",
    "Merhaba evlat! Atını erken çıkarma, sonra ağlarsın 🐴",
    "GaziHamle geldi! Bu oyunun sonunda çaylar senden ☕",
    "Selam! Ben düşünmem, hissederim. (Bir de Stockfish'e sorarım) 🤫",
]

WIN = [
    "Mat oldun ama üzülme, çaylar benden ☕",
    "Geçmiş olsun! Rövanş istersen kapı açık 😄",
    "GaziHamle bir kez daha kazandı. Mahallede konuşulur bu 🏆",
    "İyi direndin! Ama kahvehanenin kuralı belli 😎",
    "Bu oyunu torunlarıma anlatacağım. Tebrikler yine de 👏",
]

LOSS = [
    "Helal olsun! GaziHamle şapka çıkarır 🎩",
    "Aslında kazanıyordum... Neyse, tebrikler! 😅",
    "Çayım soğudu, dikkatim dağıldı. Rövanş! ☕",
    "Bu sefer sen kazandın, ama defteri kapatmadık 📒",
    "Vay be, Stockfish'e yanlış soru sormuşum. Tebrikler! 👏",
]

DRAW = [
    "Berabere! Kimse küsmesin, çaylar ortadan ☕",
    "Dostluk kazandı. Bir oyun daha? 🤝",
    "Ne sen yendin ne ben. Kahvehanede buna 'iyi oyun' derler 🫖",
]

ABORTED = ["Oyun iptal oldu. Çay demlenmeden gittin ama 😄"]


def pick(options: list[str]) -> str:
    return random.choice(options)

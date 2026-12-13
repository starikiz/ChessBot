"""Ortam degiskenlerinden ayarlari okur."""
import os
from pathlib import Path


def _load_env_file() -> None:
    """Proje klasorundeki .env dosyasini okur (ortam degiskeni eklenemeyen paneller icin).
    Zaten tanimli ortam degiskenlerinin ustune yazmaz."""
    path = Path(__file__).resolve().parent.parent / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()


def _bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "evet", "on")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


LICHESS_TOKEN = os.getenv("LICHESS_TOKEN", "").strip()
LICHESS_URL = os.getenv("LICHESS_URL", "https://lichess.org").rstrip("/")

# Bir motor servisine hamle basina en fazla kac saniye beklenir
ENGINE_TIMEOUT = _int("ENGINE_TIMEOUT", 4)
# Cevap vermeyen servis kac saniye devre disi kalir
ENGINE_COOLDOWN = _int("ENGINE_COOLDOWN", 300)

# Hugging Face Space'teki Stockfish API'si (hf-space/ klasoru)
HF_ENGINE_URL = os.getenv("HF_ENGINE_URL", "https://ghhg10-ghjellyfin.hf.space").strip().rstrip("/")
# Space gizli (private) oldugu icin Hugging Face okuma token'i gerekir
HF_TOKEN = os.getenv("HF_TOKEN", "").strip()
# Space'te API_KEY tanimlandiysa ayni deger
HF_API_KEY = os.getenv("HF_API_KEY", "").strip()
HF_COOLDOWN = _int("HF_COOLDOWN", 120)

# Bos kalinca cevrimici botlara otomatik puanli davet (ghbot/matchmaker.py)
AUTO_CHALLENGE = _bool("AUTO_CHALLENGE", True)
AUTO_RATED = _bool("AUTO_RATED", True)
AUTO_CLOCK_LIMIT = _int("AUTO_CLOCK_LIMIT", 180)     # saniye (3 dk)
AUTO_CLOCK_INC = _int("AUTO_CLOCK_INC", 2)           # hamle basi ek sure (sn)
AUTO_PERF = os.getenv("AUTO_PERF", "blitz")          # puan karsilastirmasi icin tempo
AUTO_RATING_RANGE = _int("AUTO_RATING_RANGE", 300)   # +- puan farki (puanim gecici ise 2 kati)
AUTO_INTERVAL = _int("AUTO_INTERVAL", 60)            # kac saniyede bir kontrol
AUTO_SAME_BOT_COOLDOWN = _int("AUTO_SAME_BOT_COOLDOWN", 3600)  # ayni bota tekrar davet araligi
AUTO_TRIES_PER_TICK = _int("AUTO_TRIES_PER_TICK", 2)  # bir turda en fazla kac bota davet
AUTO_RETRY_WAIT = _int("AUTO_RETRY_WAIT", 180)       # reddedilen/cevapsiz davetten sonra bekleme (sn)
AUTO_FRIENDLY_CHANCE = _int("AUTO_FRIENDLY_CHANCE", 70)  # davetlerin %70'i once kabul eden botlara
AUTO_FRIENDLY_COOLDOWN = _int("AUTO_FRIENDLY_COOLDOWN", 6 * 3600)  # reddeden dost bot 6 saat one alinmaz
# Rakip secimi: biraz daha zayif botlar tercih edilir
AUTO_TARGET_BELOW = _int("AUTO_TARGET_BELOW", 150)   # hedef rakip puani = benim puanim - 150
AUTO_MAX_ABOVE = _int("AUTO_MAX_ABOVE", 100)         # benden en fazla 100 puan yuksek bot
# Ara sira yavas tempo
AUTO_SLOW_CHANCE = _int("AUTO_SLOW_CHANCE", 20)      # davetlerin %20'si yavas tempo
AUTO_SLOW_LIMIT = _int("AUTO_SLOW_LIMIT", 600)       # 10 dk
AUTO_SLOW_INC = _int("AUTO_SLOW_INC", 5)             # +5 sn
AUTO_SLOW_PERF = os.getenv("AUTO_SLOW_PERF", "rapid")
# Puanli bot maclarinda daha uzun dusunme (en fazla)
BOT_RATED_THINK_MS = _int("BOT_RATED_THINK_MS", 8000)          # blitz/bullet
BOT_RATED_SLOW_THINK_MS = _int("BOT_RATED_SLOW_THINK_MS", 15000)  # rapid/classical

# Maia + Stockfish karma oyun tarzi (ayrinti: ghbot/style.py)
USE_STYLE = _bool("USE_STYLE", True)
MAIA_TOP_ELO = _int("MAIA_TOP_ELO", 2200)            # Maia-2'de 2000 ustu tek grup
HUMAN_ELO_BONUS = _int("HUMAN_ELO_BONUS", 200)       # insanlara karsi: rakip puani + bu kadar
HUMAN_STRONG_ABOVE = _int("HUMAN_STRONG_ABOVE", 2000)
HUMAN_STOCKFISH_ABOVE = _int("HUMAN_STOCKFISH_ABOVE", 2800)
THRESHOLD_HIGH_CP = _int("THRESHOLD_HIGH_CP", 200)   # yuksek esik: 2 piyon
THRESHOLD_MID_CP = _int("THRESHOLD_MID_CP", 100)     # 1 piyon
THRESHOLD_STOCKFISH_CP = _int("THRESHOLD_STOCKFISH_CP", 30)  # Stockfish ana mod: 0.3 piyon
THRESHOLD_HUMAN_SF_CP = _int("THRESHOLD_HUMAN_SF_CP", 50)    # >2800 insana Stockfish modu: 0.5 piyon (biraz daha insansi)

# Gambit repertuvari (puanli bot maclari haric)
USE_GAMBITS = _bool("USE_GAMBITS", True)
GAMBIT_CHANCE = _int("GAMBIT_CHANCE", 50)   # oyunlarin yuzde kacinda
# Bu kullanicilara karsi (virgulle ayrilmis Lichess id) gambit her zaman acik
GAMBIT_ALWAYS_VS = {u.strip().lower() for u in os.getenv("GAMBIT_ALWAYS_VS", "").split(",") if u.strip()}

# Rakibe ozel guclenme (insanlara karsi Maia modunda)
USE_LEARNING = _bool("USE_LEARNING", True)
LEARN_LOSS_BONUS = _int("LEARN_LOSS_BONUS", 50)   # kayip basina Maia +50
LEARN_DRAW_BONUS = _int("LEARN_DRAW_BONUS", 25)   # beraberlik basina +25
LEARN_MAX_BONUS = _int("LEARN_MAX_BONUS", 300)    # en fazla +300

# Lichess oyun sonu tablolari (7 ve daha az tas)
USE_TABLEBASE = _bool("USE_TABLEBASE", True)
TABLEBASE_URL = os.getenv("TABLEBASE_URL", "https://tablebase.lichess.ovh/standard")

# Sunucunun icindeki Stockfish (Dockerfile kurar)
USE_LOCAL_STOCKFISH = _bool("USE_LOCAL_STOCKFISH", True)
STOCKFISH_PATH = os.getenv("STOCKFISH_PATH", "").strip()
STOCKFISH_HASH_MB = max(1, _int("STOCKFISH_HASH_MB", 64))
STOCKFISH_THREADS = max(1, _int("STOCKFISH_THREADS", 1))
STOCKFISH_MAX_TIME = max(0.05, _int("STOCKFISH_MAX_TIME_MS", 5000) / 1000)

# stockfish.online (Hugging Face calismazsa yedek; derinlik en fazla 15)
USE_SFO = _bool("USE_SFO", True)
SFO_URL = os.getenv("SFO_URL", "https://stockfish.online/api/s/v2.php")
SFO_DEPTH = max(1, min(_int("SFO_DEPTH", 15), 15))

MAX_GAMES = max(1, _int("MAX_GAMES", 2))
ALLOWED_SPEEDS = {
    s.strip() for s in os.getenv("ALLOWED_SPEEDS", "bullet,blitz,rapid,classical").split(",") if s.strip()
}
ALLOWED_VARIANTS = {"standard", "fromPosition"}
ACCEPT_RATED = _bool("ACCEPT_RATED", True)
ACCEPT_CASUAL = _bool("ACCEPT_CASUAL", True)
ACCEPT_BOTS = _bool("ACCEPT_BOTS", True)
USE_BOOK = _bool("USE_BOOK", True)

# Bos birakilirsa ghbot/messages.py icinden rastgele esprili mesaj secilir
GREETING = os.getenv("GREETING", "")
GOODBYE = os.getenv("GOODBYE", "")

PORT = _int("PORT", 8080)

# Uyku modlu platformlar (Render vb.) icin: bot bu adresi duzenli ziyaret eder.
# Render bu degiskeni kendisi verir; baska platformlarda KEEPALIVE_URL ile elle ayarlanabilir.
KEEPALIVE_URL = (os.getenv("KEEPALIVE_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip()
KEEPALIVE_MINUTES = max(1, _int("KEEPALIVE_MINUTES", 10))

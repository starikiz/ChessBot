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

ENGINE_URL = os.getenv("ENGINE_URL", "https://chess-api.com/v1")
ENGINE_DEPTH = min(_int("ENGINE_DEPTH", 18), 18)
ENGINE_THINK_MS = min(_int("ENGINE_THINK_MS", 100), 100)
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

# Lichess oyun sonu tablolari (7 ve daha az tas)
USE_TABLEBASE = _bool("USE_TABLEBASE", True)
TABLEBASE_URL = os.getenv("TABLEBASE_URL", "https://tablebase.lichess.ovh/standard")

# Sunucunun icindeki Stockfish (Dockerfile kurar)
USE_LOCAL_STOCKFISH = _bool("USE_LOCAL_STOCKFISH", True)
STOCKFISH_PATH = os.getenv("STOCKFISH_PATH", "").strip()
STOCKFISH_HASH_MB = max(1, _int("STOCKFISH_HASH_MB", 64))
STOCKFISH_THREADS = max(1, _int("STOCKFISH_THREADS", 1))
STOCKFISH_MAX_TIME = max(0.05, _int("STOCKFISH_MAX_TIME_MS", 5000) / 1000)

# stockfish.online (chess-api.com calismazsa yedek; derinlik en fazla 15)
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

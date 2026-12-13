"""Rakibe gore oyun tarzi (Maia / Stockfish karmasi) secimi.

| Rakip                 | Mod                                   | Esik      |
|-----------------------|---------------------------------------|-----------|
| Bot, puanli           | Stockfish ana, Maia uslup             | 0.3 piyon |
| Bot, puansiz          | Maia en ust seviye + Stockfish kontrol | 2 piyon   |
| Insan, <= 2000        | Maia (puan + 200 + gecmis) + kontrol   | 2 piyon   |
| Insan, 2000 - 2800    | Maia en ust seviye + Stockfish kontrol | 1 piyon   |
| Insan, > 2800         | Stockfish ana, Maia uslup             | 0.3 piyon |

"gecmis": bu insana her kayip +50, her beraberlik +25 (en fazla +300).
"""
from dataclasses import dataclass

from . import config, gambits


@dataclass
class Style:
    mode: str            # "maia" veya "stockfish"
    maia_elo: int
    opp_elo: int
    threshold_cp: int
    speed: str
    reason: str
    max_think: float | None = None   # saniye; None = normal dusunme suresi
    gambit: bool = False              # bu oyunda gambit repertuvari (gambits.py)

    @property
    def use_book(self) -> bool:
        # Maia acilislari zaten insan gibi oynar; kitap sadece Stockfish ana modda
        return self.mode == "stockfish"


def pick_style(opponent: dict, rated: bool, speed: str, bonus: int = 0, bonus_note: str = "") -> Style:
    """bonus: bu insana karsi gecmis kayiplardan gelen ek Maia puani (learning.py).
    Gambit repertuvari puanli bot maclari disinda %GAMBIT_CHANCE ihtimalle acilir."""
    style = _pick(opponent, rated, speed, bonus, bonus_note)
    always = (opponent.get("id") or "").lower() in config.GAMBIT_ALWAYS_VS
    if always or (not (opponent.get("title") == "BOT" and rated) and gambits.wants_gambit()):
        style.gambit = True
        style.reason += ", gambit"
    return style


def _pick(opponent: dict, rated: bool, speed: str, bonus: int, bonus_note: str) -> Style:
    is_bot = opponent.get("title") == "BOT"
    rating = opponent.get("rating") or 1500
    top = config.MAIA_TOP_ELO

    if is_bot and rated:
        slow = speed in ("rapid", "classical", "correspondence")
        think = (config.BOT_RATED_SLOW_THINK_MS if slow else config.BOT_RATED_THINK_MS) / 1000
        return Style("stockfish", top, rating, config.THRESHOLD_STOCKFISH_CP, speed, "bot, puanli", think)
    if is_bot:
        return Style("maia", top, rating, config.THRESHOLD_HIGH_CP, speed, "bot, puansiz")
    if rating > config.HUMAN_STOCKFISH_ABOVE:
        return Style("stockfish", top, rating, config.THRESHOLD_STOCKFISH_CP, speed,
                     f"insan {rating} > {config.HUMAN_STOCKFISH_ABOVE}")
    if rating > config.HUMAN_STRONG_ABOVE:
        return Style("maia", top, rating, config.THRESHOLD_MID_CP, speed,
                     f"insan {rating} > {config.HUMAN_STRONG_ABOVE}")
    maia_elo = max(1100, min(top, rating + config.HUMAN_ELO_BONUS + bonus))
    reason = f"insan {rating}" + (f", {bonus_note}" if bonus_note else "")
    return Style("maia", maia_elo, rating, config.THRESHOLD_HIGH_CP, speed, reason)

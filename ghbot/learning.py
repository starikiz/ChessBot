"""Rakibe ozel yavas yavas guclenme (sadece insanlara karsi Maia modunda).

Bot bir insana kaybettikce o kisiye karsi Maia seviyesi biraz yukselir:
kayip basina +LEARN_LOSS_BONUS, beraberlik basina +LEARN_DRAW_BONUS, en fazla
+LEARN_MAX_BONUS. Kazanmak seviyeyi dusurmez.

Gecmis Lichess'teki oyun kayitlarindan hesaplanir; Render'in diski silinse de
kaybolmaz, ayri bir veritabani gerekmez.
"""
import json
import logging

from . import config

log = logging.getLogger("ghbot.learning")

IGNORED_STATUS = {"aborted", "noStart", "created", "started"}


def record_vs(api, my_id: str, opp_id: str, max_games: int = 50) -> tuple[int, int, int]:
    """(kazanma, beraberlik, kayip) - botun bu rakiple bitmis oyunlari."""
    r = api.get(f"/api/games/user/{my_id}",
                params={"vs": opp_id, "max": max_games, "moves": "false",
                        "finished": "true", "ongoing": "false"},
                headers={"Accept": "application/x-ndjson"}, timeout=20)
    r.raise_for_status()
    wins = draws = losses = 0
    for line in r.text.splitlines():
        if not line.strip():
            continue
        g = json.loads(line)
        if g.get("status") in IGNORED_STATUS:
            continue
        white_id = (g.get("players", {}).get("white", {}).get("user") or {}).get("id")
        my_color = "white" if white_id == my_id else "black"
        winner = g.get("winner")
        if winner is None:
            draws += 1
        elif winner == my_color:
            wins += 1
        else:
            losses += 1
    return wins, draws, losses


def bonus_from_record(draws: int, losses: int) -> int:
    return min(config.LEARN_MAX_BONUS,
               losses * config.LEARN_LOSS_BONUS + draws * config.LEARN_DRAW_BONUS)


def opponent_bonus(api, my_id: str, opp_id: str) -> tuple[int, str]:
    """Bu rakibe karsi eklenecek Maia puani ve aciklama. Hata olursa 0."""
    if not config.USE_LEARNING or not opp_id:
        return 0, ""
    try:
        w, d, l = record_vs(api, my_id, opp_id)
    except Exception as e:  # ag hatasi oyunu engellemesin
        log.warning("%s ile gecmis alinamadi: %s", opp_id, e)
        return 0, ""
    bonus = bonus_from_record(d, l)
    return bonus, f"gecmis {w}G {d}B {l}M -> +{bonus}"

"""Sunucunun icinde calisan Stockfish (dis servisler cevap vermezse kullanilir)."""
import atexit
import logging
import os
import shutil
import threading

import chess
import chess.engine

from . import config

log = logging.getLogger("ghbot.stockfish")

_lock = threading.Lock()
_engine: chess.engine.SimpleEngine | None = None
_unavailable = False


def _find_binary() -> str | None:
    if config.STOCKFISH_PATH:
        return config.STOCKFISH_PATH
    for candidate in (shutil.which("stockfish"), "/usr/games/stockfish", "/usr/bin/stockfish"):
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def _get_engine() -> chess.engine.SimpleEngine | None:
    global _engine, _unavailable
    if _engine is not None or _unavailable:
        return _engine
    path = _find_binary()
    if not path:
        log.warning("Stockfish bulunamadi; sunucu ici Stockfish kullanilmayacak")
        _unavailable = True
        return None
    try:
        _engine = chess.engine.SimpleEngine.popen_uci(path)
        _engine.configure({"Hash": config.STOCKFISH_HASH_MB, "Threads": config.STOCKFISH_THREADS})
        log.info("Sunucu ici Stockfish hazir: %s", _engine.id.get("name", path))
    except Exception as e:  # noqa: BLE001
        log.warning("Stockfish baslatilamadi: %s", e)
        _engine = None
        _unavailable = True
    return _engine


def _restart() -> None:
    global _engine
    try:
        if _engine is not None:
            _engine.quit()
    except Exception:  # noqa: BLE001
        pass
    _engine = None


def shutdown() -> None:
    """Program kapanirken Stockfish islemini de kapat."""
    with _lock:
        _restart()


# python-chess motoru arka plan is parcacigiyla calisir; normal atexit bu is parcacigi
# bitene kadar beklenir. Bu kayit is parcaciklari beklenmeden once calisir.
try:
    threading._register_atexit(shutdown)  # type: ignore[attr-defined]
except Exception:  # noqa: BLE001
    atexit.register(shutdown)


def think_time(my_time_ms: int | None, inc_ms: int | None = None) -> float:
    """Hamle basina dusunme suresi (saniye): kalan surenin 1/40'i + artisin %80'i,
    en fazla STOCKFISH_MAX_TIME. Kalan sureden asla fazla harcamaz."""
    if my_time_ms is None:
        return config.STOCKFISH_MAX_TIME
    budget = my_time_ms / 1000 / 40 + (inc_ms or 0) / 1000 * 0.8
    budget = min(budget, my_time_ms / 1000 / 4)  # sure cok azsa guvenlik payi
    return max(0.05, min(config.STOCKFISH_MAX_TIME, budget))


def analyse(board: chess.Board, my_time_ms: int | None, inc_ms: int | None = None):
    """(hamle, beyaz bakis acisiyla puan, mat) dondurur; olmazsa None."""
    if not config.USE_LOCAL_STOCKFISH:
        return None
    with _lock:  # ayni anda birden fazla oyun tek motoru sirayla kullanir
        engine = _get_engine()
        if engine is None:
            return None
        try:
            result = engine.play(board, chess.engine.Limit(time=think_time(my_time_ms, inc_ms)),
                                 info=chess.engine.INFO_SCORE)
        except Exception as e:  # noqa: BLE001 - motor coktuyse bir sonraki hamlede yeniden baslat
            log.warning("Stockfish hatasi, yeniden baslatilacak: %s", e)
            _restart()
            return None
    if result.move is None:
        return None
    score = result.info.get("score")
    if score is None:
        return result.move, None, None
    white = score.white()
    if white.is_mate():
        return result.move, None, white.mate()
    return result.move, white.score() / 100, None

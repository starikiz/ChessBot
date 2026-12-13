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


def warm_up() -> None:
    """Motoru onceden baslatir; sure azken ilk acilisi (~8 sn) beklemek oyunu kaybettirir."""
    if not config.USE_LOCAL_STOCKFISH:
        return
    with _lock:
        _get_engine()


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


def think_time(my_time_ms: int | None, inc_ms: int | None = None, max_time: float | None = None) -> float:
    """Hamle basina dusunme suresi (saniye), kalan sureden asla fazla harcamaz.

    Normal: kalan surenin 1/40'i + artisin %80'i, en fazla STOCKFISH_MAX_TIME.
    max_time verilirse (puanli bot maclari): kalan surenin 1/30'u + artisin tamami,
    en fazla max_time.
    """
    if max_time is None:
        cap, divisor, inc_share = config.STOCKFISH_MAX_TIME, 40, 0.8
    else:
        cap, divisor, inc_share = max_time, 30, 1.0
    if my_time_ms is None:
        return cap
    budget = my_time_ms / 1000 / divisor + (inc_ms or 0) / 1000 * inc_share
    budget = min(budget, my_time_ms / 1000 / 4)  # sure cok azsa guvenlik payi
    return max(0.05, min(cap, budget))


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


def compare(board: chess.Board, move: chess.Move, seconds: float = 0.4):
    """(en iyi hamlenin puani, verilen hamlenin puani) - sira gelen taraf icin cp. Olmazsa None."""
    if not config.USE_LOCAL_STOCKFISH:
        return None
    with _lock:
        engine = _get_engine()
        if engine is None:
            return None
        try:
            limit = chess.engine.Limit(time=seconds)
            best = engine.analyse(board, limit)["score"].pov(board.turn).score(mate_score=10000)
            played = engine.analyse(board, limit, root_moves=[move])["score"].pov(board.turn).score(mate_score=10000)
        except Exception as e:  # noqa: BLE001
            log.warning("Stockfish karsilastirma hatasi: %s", e)
            _restart()
            return None
    if best is None or played is None:
        return None
    return best, played

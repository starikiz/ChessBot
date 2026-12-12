"""Hamle secimi.

Sirasiyla denenir:
  1. Lichess acilis veritabani (masters) - acilista hizli ve guclu hamleler
  2. Lichess oyun sonu tablolari - 7 ve daha az tasta kesin dogru hamle
  3. Hugging Face Space'teki Stockfish 17.1 (2 cekirdek, asil guc)
  4. chess-api.com (Stockfish, ucretsiz)
  5. stockfish.online (Stockfish, ucretsiz, derinlik en fazla 15)
  6. Lichess bulut analizi (cloud-eval)
  7. Sunucunun icindeki Stockfish
  8. Basit yerel arama (son care; asla hamlesiz kalmamak icin)
"""
import logging
import random
import time
from dataclasses import dataclass

import chess
import requests

from . import config, local_stockfish


@dataclass
class MoveResult:
    move: chess.Move
    score: float | None = None  # beyaz bakis acisiyla, piyon cinsinden (bilinmiyorsa None)
    mate: int | None = None     # beyaz bakis acisiyla mat sayisi (+ beyaz mat eder)

log = logging.getLogger("ghbot.engine")

_session = requests.Session()
_session.headers["User-Agent"] = "GHBot (lichess bot)"


def _legal(board: chess.Board, uci: str | None) -> chess.Move | None:
    if not uci:
        return None
    try:
        move = chess.Move.from_uci(uci)
    except ValueError:
        return None
    return move if move in board.legal_moves else None


def _from_book(board: chess.Board) -> chess.Move | None:
    if not config.USE_BOOK or board.ply() > 16:
        return None
    try:
        r = _session.get(
            "https://explorer.lichess.ovh/masters",
            params={"fen": board.fen(), "moves": 5, "topGames": 0},
            headers={"Authorization": f"Bearer {config.LICHESS_TOKEN}"},
            timeout=3,
        )
        r.raise_for_status()
        moves = r.json().get("moves", [])
    except Exception as e:  # noqa: BLE001
        log.debug("Acilis kitabi hatasi: %s", e)
        return None
    moves = [m for m in moves if m["white"] + m["draws"] + m["black"] >= 50]
    if not moves:
        return None
    # Oynanma sayisina gore agirlikli secim -> cesitlilik
    weights = [m["white"] + m["draws"] + m["black"] for m in moves]
    pick = random.choices(moves, weights=weights, k=1)[0]
    return _legal(board, pick["uci"])


def _score(cp_pawns, mate) -> tuple[float | None, int | None]:
    """Beyaz bakis acisiyla puan (piyon cinsinden). Mat varsa +-(100 - hamle sayisi)."""
    if mate is not None:
        mate = int(mate)
        return (100 - abs(mate)) * (1 if mate > 0 else -1), mate
    if cp_pawns is None:
        return None, None
    return float(cp_pawns), None


class Breaker:
    """Cevap vermeyen servisi her hamlede beklememek icin bir sure devre disi birakir."""

    def __init__(self, name: str):
        self.name = name
        self.until = 0.0

    def available(self) -> bool:
        return time.monotonic() >= self.until

    def block(self, seconds: int, reason: str) -> None:
        self.until = time.monotonic() + seconds
        log.warning("%s %s; %s sn boyunca kullanilmayacak", self.name, reason, seconds)


_chess_api = Breaker("chess-api.com")
_sfo = Breaker("stockfish.online")


def _from_chess_api(board: chess.Board, depth: int, think_ms: int, timeout: float) -> MoveResult | None:
    if not _chess_api.available():
        return None
    payload = {"fen": board.fen(), "depth": depth, "maxThinkingTime": think_ms}
    try:
        r = _session.post(config.ENGINE_URL, json=payload, timeout=timeout)
        r.raise_for_status()
        data = r.json()
    except Exception as e:  # noqa: BLE001
        _chess_api.block(config.ENGINE_COOLDOWN, f"cevap vermedi ({type(e).__name__})")
        return None
    if isinstance(data, list):  # birden fazla varyant istenirse liste donebilir
        data = data[0] if data else {}
    move = _legal(board, data.get("move") or data.get("lan"))
    if not move:
        log.warning("chess-api gecersiz yanit: %s", data)
        return None
    log.info("chess-api: %s (derinlik %s, eval %s, mat %s)", move.uci(), data.get("depth"),
             data.get("eval"), data.get("mate"))
    score, mate = _score(data.get("eval"), data.get("mate"))
    return MoveResult(move, score, mate)


def _from_stockfish_online(board: chess.Board, depth: int, timeout: float) -> MoveResult | None:
    if not config.USE_SFO or not _sfo.available():
        return None
    try:
        r = _session.get(config.SFO_URL, params={"fen": board.fen(), "depth": depth}, timeout=timeout)
        if r.status_code == 429:
            _sfo.block(60, "hiz siniri (429)")
            return None
        r.raise_for_status()
        data = r.json()
    except Exception as e:  # noqa: BLE001
        _sfo.block(config.ENGINE_COOLDOWN, f"cevap vermedi ({type(e).__name__})")
        return None
    if not data.get("success"):
        log.warning("stockfish.online hata dondurdu: %s", data.get("error") or data.get("data"))
        return None
    # "bestmove e2e4 ponder e7e5"
    parts = (data.get("bestmove") or "").split()
    move = _legal(board, parts[1] if len(parts) > 1 else None)
    if not move:
        log.warning("stockfish.online gecersiz yanit: %s", data)
        return None
    log.info("stockfish.online: %s (derinlik %s, eval %s, mat %s)", move.uci(), depth,
             data.get("evaluation"), data.get("mate"))
    score, mate = _score(data.get("evaluation"), data.get("mate"))
    return MoveResult(move, score, mate)


_hf = Breaker("Hugging Face Stockfish")


def hf_headers() -> dict:
    headers = {}
    if config.HF_TOKEN:
        headers["Authorization"] = f"Bearer {config.HF_TOKEN}"
    if config.HF_API_KEY:
        headers["X-Api-Key"] = config.HF_API_KEY
    return headers


def _from_hf(board: chess.Board, movetime_ms: int, extra_wait: float = 5.0) -> MoveResult | None:
    """Hugging Face Space'teki guclu Stockfish'e sorar."""
    if not config.HF_ENGINE_URL or not _hf.available():
        return None
    try:
        r = _session.post(f"{config.HF_ENGINE_URL}/move",
                          json={"fen": board.fen(), "movetime_ms": movetime_ms},
                          headers=hf_headers(), timeout=movetime_ms / 1000 + extra_wait)
        if r.status_code in (401, 403, 404):
            _hf.block(config.HF_COOLDOWN, f"erisim reddedildi ({r.status_code}); HF_TOKEN dogru mu?")
            return None
        r.raise_for_status()
        data = r.json()
    except Exception as e:  # noqa: BLE001
        _hf.block(config.HF_COOLDOWN, f"cevap vermedi ({type(e).__name__})")
        return None
    move = _legal(board, data.get("move"))
    if not move:
        log.warning("Hugging Face Stockfish gecersiz yanit: %s", data)
        return None
    cp = data.get("score_cp")
    score, mate = _score(cp / 100 if cp is not None else None, data.get("mate"))
    log.info("HF Stockfish: %s (derinlik %s, eval %s, mat %s, %s ms)", move.uci(), data.get("depth"),
             score, mate, data.get("time_ms"))
    return MoveResult(move, score, mate)


def _from_hf_play(board: chess.Board, movetime_ms: int, extra_wait: float, style) -> MoveResult | None:
    """Maia + Stockfish karma secim (Hugging Face Space /play)."""
    if not config.HF_ENGINE_URL or not _hf.available():
        return None
    payload = {"fen": board.fen(), "movetime_ms": movetime_ms, "mode": style.mode,
               "maia_elo": style.maia_elo, "opp_elo": style.opp_elo,
               "threshold_cp": style.threshold_cp, "speed": style.speed}
    try:
        r = _session.post(f"{config.HF_ENGINE_URL}/play", json=payload, headers=hf_headers(),
                          timeout=movetime_ms / 1000 + extra_wait)
        if r.status_code in (401, 403):
            _hf.block(config.HF_COOLDOWN, f"erisim reddedildi ({r.status_code}); HF_TOKEN dogru mu?")
            return None
        if r.status_code == 404:  # eski Space surumu: /play yok, saf Stockfish'e dus
            log.warning("Hugging Face Space'te /play yok; saf Stockfish kullanilacak")
            return None
        r.raise_for_status()
        data = r.json()
    except Exception as e:  # noqa: BLE001
        _hf.block(config.HF_COOLDOWN, f"cevap vermedi ({type(e).__name__})")
        return None
    move = _legal(board, data.get("move"))
    if not move:
        log.warning("Hugging Face /play gecersiz yanit: %s", data)
        return None
    cp = data.get("score_cp")
    score, mate = _score(cp / 100 if cp is not None else None, data.get("mate"))
    log.info("HF %s: %s [%s] (maia sira %s, olasilik %s, kayip %s cp, eval %s, %s ms)", style.mode,
             move.uci(), data.get("source"), data.get("maia_rank"), data.get("maia_prob"),
             data.get("loss_cp"), score, data.get("time_ms"))
    return MoveResult(move, score, mate)


def _from_tablebase(board: chess.Board, timeout: float = 3) -> MoveResult | None:
    """7 ve daha az tasli pozisyonlarda kesin dogru hamle (Lichess oyun sonu tablolari)."""
    if not config.USE_TABLEBASE or len(board.piece_map()) > 7 or board.castling_rights:
        return None
    try:
        r = _session.get(config.TABLEBASE_URL, params={"fen": board.fen()}, timeout=timeout)
        r.raise_for_status()
        data = r.json()
    except Exception as e:  # noqa: BLE001
        log.warning("Oyun sonu tablosu hatasi: %s", e)
        return None
    category = data.get("category")
    moves = data.get("moves") or []
    if category not in ("win", "loss", "draw", "cursed-win", "blessed-loss") or not moves:
        return None
    move = _legal(board, moves[0].get("uci"))
    if not move:
        return None
    # Puan: kazanc/kayip icin +-50, diger durumlarda 0 (beyaz bakis acisiyla)
    side = 1 if board.turn == chess.WHITE else -1
    score = {"win": 50.0, "loss": -50.0}.get(category, 0.0) * side
    log.info("Oyun sonu tablosu: %s (%s)", move.uci(), category)
    return MoveResult(move, score)


def _from_cloud_eval(board: chess.Board) -> MoveResult | None:
    try:
        r = _session.get(
            f"{config.LICHESS_URL}/api/cloud-eval",
            params={"fen": board.fen(), "multiPv": 1},
            headers={"Authorization": f"Bearer {config.LICHESS_TOKEN}"},
            timeout=3,
        )
        if r.status_code != 200:
            return None
        pv = r.json()["pvs"][0]
        move = _legal(board, pv["moves"].split()[0])
        if not move:
            return None
        cp = pv.get("cp")
        score, mate = _score(cp / 100 if cp is not None else None, pv.get("mate"))
        return MoveResult(move, score, mate)
    except Exception:  # noqa: BLE001
        return None


# ---------------- Yerel yedek arama (cok basit) ----------------
_VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330, chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


def _evaluate(board: chess.Board) -> int:
    if board.is_checkmate():
        return -100000
    if board.is_game_over():
        return 0
    score = 0
    for piece_type, val in _VALUES.items():
        score += val * (len(board.pieces(piece_type, board.turn)) - len(board.pieces(piece_type, not board.turn)))
    return score


def _negamax(board: chess.Board, depth: int, alpha: int, beta: int) -> int:
    if depth == 0 or board.is_game_over():
        return _evaluate(board)
    best = -10**9
    for move in sorted(board.legal_moves, key=board.is_capture, reverse=True):
        board.push(move)
        score = -_negamax(board, depth - 1, -beta, -alpha)
        board.pop()
        best = max(best, score)
        alpha = max(alpha, score)
        if alpha >= beta:
            break
    return best


def _local(board: chess.Board) -> chess.Move:
    best_move, best_score = None, -10**9
    moves = list(board.legal_moves)
    random.shuffle(moves)
    for move in moves:
        board.push(move)
        score = -_negamax(board, 2, -10**9, 10**9)
        board.pop()
        if score > best_score:
            best_move, best_score = move, score
    log.warning("Yerel yedek motor kullanildi: %s", best_move)
    return best_move


def choose_move(board: chess.Board, my_time_ms: int | None = None, inc_ms: int | None = None,
                style=None) -> MoveResult:
    """Verilen pozisyon icin en iyi hamleyi (ve biliniyorsa puanini) dondurur."""
    legal = list(board.legal_moves)
    if len(legal) == 1:
        return MoveResult(legal[0])

    low_time = my_time_ms is not None and my_time_ms < 15_000
    very_low = my_time_ms is not None and my_time_ms < 4_000

    if not very_low and (style is None or style.use_book):
        move = _from_book(board)
        if move:
            log.info("Acilis kitabi: %s", move.uci())
            return MoveResult(move)

    tb_timeout = 3.0 if my_time_ms is None else max(0.3, min(3.0, my_time_ms / 1000 / 20))
    result = _from_tablebase(board, tb_timeout)
    if result:
        return result

    # 1) Hugging Face'teki guclu Stockfish (dusunme suresi saate gore)
    max_think = getattr(style, "max_think", None)
    movetime_ms = int(local_stockfish.think_time(my_time_ms, inc_ms, max_think) * 1000)
    if my_time_ms is None or my_time_ms > 3_000:
        # ag gecikmesi icin ek bekleme: en fazla 5 sn, sure azken daha az
        extra = 5.0 if my_time_ms is None else max(1.0, min(5.0, my_time_ms / 1000 / 20))
        result = None
        if style is not None:
            result = _from_hf_play(board, movetime_ms, extra, style)
        if result is None:
            result = _from_hf(board, movetime_ms, extra)
        if result:
            return result

    depth = config.ENGINE_DEPTH
    if very_low:
        depth = min(depth, 10)
    elif low_time:
        depth = min(depth, 14)

    # Her servise ayrilan bekleme suresi: kalan surenin en fazla 1/40'i
    timeout = float(config.ENGINE_TIMEOUT)
    if my_time_ms is not None:
        timeout = max(1.0, min(timeout, my_time_ms / 1000 / 40))

    # 2) chess-api.com
    result = _from_chess_api(board, depth, config.ENGINE_THINK_MS, timeout)
    if result:
        return result

    # 3) stockfish.online
    sfo_depth = min(depth, config.SFO_DEPTH)
    if low_time:
        sfo_depth = min(sfo_depth, 10)
    result = _from_stockfish_online(board, sfo_depth, timeout)
    if result:
        return result

    # 4) Lichess bulut analizi (onceden hesaplanmis derin analiz, varsa)
    result = _from_cloud_eval(board)
    if result:
        log.info("Lichess cloud-eval: %s", result.move.uci())
        return result

    # 5) Sunucu ici Stockfish
    local = local_stockfish.analyse(board, my_time_ms, inc_ms)
    if local:
        move, score, mate = local
        if mate is not None:
            score = (100 - abs(mate)) * (1 if mate > 0 else -1)
        log.info("Sunucu ici Stockfish: %s (eval %s, mat %s)", move.uci(), score, mate)
        return MoveResult(move, score, mate)

    return MoveResult(_local(board))

"""Maia + Stockfish karma hamle secimi.

Iki mod:
  maia      : Maia hamleyi secer, Stockfish kontrol eder. Maia'nin tercihi en iyi hamleden
              threshold_cp'den fazla kaybettiriyorsa Maia'nin siradaki tercihine gecilir;
              hicbiri uygun degilse Stockfish'in hamlesi oynanir.
  stockfish : Stockfish en iyi hamleleri bulur. En iyiden threshold_cp'den az geride kalan
              hamleler arasindan Maia'nin en insansi buldugu secilir.
"""
from dataclasses import dataclass

import chess
import chess.engine

MATE = 100_000
MAX_MAIA_CANDIDATES = 4
MIN_MAIA_PROB = 0.03
STOCKFISH_MULTIPV = 5


@dataclass
class Options:
    mode: str = "maia"
    maia_elo: int = 1900
    opp_elo: int = 1500
    threshold_cp: int = 200
    movetime_ms: int = 2000
    speed: str = "rapid"


def _cp(info) -> int:
    """Hamle yapacak taraf acisindan santipiyon (mat buyuk sayi)."""
    return info["score"].relative.score(mate_score=MATE)


def _white(info, board: chess.Board):
    w = info["score"].white()
    if w.is_mate():
        return None, w.mate()
    return w.score(), None


def _result(board, move, info, source, **extra):
    cp, mate = _white(info, board) if info else (None, None)
    out = {"move": move.uci(), "source": source, "score_cp": cp, "mate": mate}
    out.update(extra)
    return out


def choose(board: chess.Board, opts: Options, engine, maia) -> dict:
    total = opts.movetime_ms / 1000
    probs = maia.probs(board.fen(), opts.maia_elo, opts.opp_elo, opts.speed)
    if probs:
        probs = _drop_undo(board, probs)

    if opts.mode == "stockfish" or not probs:
        return _stockfish_first(board, opts, engine, probs, total)
    return _maia_first(board, opts, engine, probs, total)


def _drop_undo(board: chess.Board, probs: dict) -> dict:
    """Kendi son hamlemizi geri alan hamleyi (Nf3 sonrasi Ng1 gibi) Maia adaylarindan cikar.
    Maia-2, beyaz sadece bir at oynamisken o ati geri goturmeyi yuksek olasilikla oneriyor;
    tas alma ve sah hamleleri haric tutulur."""
    if len(board.move_stack) < 2:
        return probs
    last = board.move_stack[-2]
    undo = chess.Move(last.to_square, last.from_square)
    if undo not in board.legal_moves or board.is_capture(undo) or board.gives_check(undo):
        return probs
    rest = {u: p for u, p in probs.items() if u != undo.uci()}
    return rest or probs


def _stockfish_first(board, opts, engine, probs, total):
    legal = board.legal_moves.count()
    infos = engine.analyse(board, total, multipv=min(STOCKFISH_MULTIPV, legal))
    infos = [i for i in infos if i.get("pv")]
    best = infos[0]
    best_cp = _cp(best)
    near = [i for i in infos if best_cp - _cp(i) <= opts.threshold_cp]
    if not probs or len(near) == 1:
        return _result(board, best["pv"][0], best, "stockfish", candidates=len(near))
    pick = max(near, key=lambda i: probs.get(i["pv"][0].uci(), 0.0))
    source = "stockfish" if pick is best else "stockfish-maia"
    return _result(board, pick["pv"][0], pick, source, candidates=len(near),
                   maia_prob=round(probs.get(pick["pv"][0].uci(), 0.0), 3),
                   loss_cp=best_cp - _cp(pick))


def _maia_first(board, opts, engine, probs, total):
    # Zamanin yarisi en iyi hamleyi bulmaya, kalani Maia adaylarini kontrol etmeye
    best = engine.analyse(board, total * 0.5, multipv=1)[0]
    best_move = best["pv"][0]
    best_cp = _cp(best)

    candidates = [chess.Move.from_uci(u) for u, p in probs.items() if p >= MIN_MAIA_PROB]
    candidates = candidates[:MAX_MAIA_CANDIDATES] or [chess.Move.from_uci(next(iter(probs)))]
    per_move = total * 0.5 / len(candidates)

    for rank, move in enumerate(candidates):
        if move == best_move:
            return _result(board, move, best, "maia" if rank == 0 else "maia-alt",
                           maia_rank=rank + 1, maia_prob=round(probs[move.uci()], 3), loss_cp=0)
        info = engine.analyse(board, per_move, multipv=1, root_moves=[move])[0]
        loss = best_cp - _cp(info)
        if loss <= opts.threshold_cp:
            return _result(board, move, info, "maia" if rank == 0 else "maia-alt",
                           maia_rank=rank + 1, maia_prob=round(probs[move.uci()], 3), loss_cp=loss)

    return _result(board, best_move, best, "stockfish-guard", maia_top=candidates[0].uci())

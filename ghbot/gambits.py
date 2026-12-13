"""Gambit repertuvari: oyunun ilk hamlelerinde saldirgan gambitler.

Insanlara ve puansiz bot maclarinda her oyunun basinda %GAMBIT_CHANCE ihtimalle acilir
(puanli bot maclarinda kapali). Pozisyon kitapta varsa gambit hamlesi oynanir; sunucu ici
Stockfish hamlenin en iyiden 2 piyondan fazla kaybettirmedigini kontrol eder.

Beyaz: Kral Gambiti, Evans Gambiti, Danimarka Gambiti, Smith-Morra Gambiti
Siyah: Albin Karsi Gambiti, Budapeste Gambiti, Benko Gambiti, Kral Gambiti'ne karsi
       kabul (2...exf4 3.Nf3 g5) veya Falkbeer (2...d5)
"""
import logging
import random

import chess

from . import config, local_stockfish

log = logging.getLogger("ghbot.gambits")

# Anahtar: baslangictan itibaren SAN hamleleri (bosluklu). Deger: sirasi gelen tarafin secenekleri.
BOOK: dict[str, list[str]] = {
    # ---------------- Beyaz ----------------
    "": ["e4"],
    "e4 e5": ["f4", "Nf3", "d4"],                 # Kral / Evans / Danimarka
    # Kral Gambiti
    "e4 e5 f4 exf4": ["Nf3"],
    "e4 e5 f4 exf4 Nf3 g5": ["h4"],
    "e4 e5 f4 exf4 Nf3 g5 h4 g4": ["Ne5"],
    "e4 e5 f4 exf4 Nf3 d6": ["d4"],
    "e4 e5 f4 exf4 Nf3 d5": ["exd5"],
    "e4 e5 f4 exf4 Nf3 Nf6": ["e5"],
    "e4 e5 f4 exf4 Nf3 Ne7": ["d4"],
    "e4 e5 f4 d5": ["exd5"],
    "e4 e5 f4 Bc5": ["Nf3"],
    "e4 e5 f4 Nc6": ["Nf3"],
    # Evans Gambiti
    "e4 e5 Nf3 Nc6": ["Bc4"],
    "e4 e5 Nf3 Nc6 Bc4 Bc5": ["b4"],
    "e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4": ["c3"],
    "e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Ba5": ["d4"],
    "e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Be7": ["d4"],
    "e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Bc5": ["d4"],
    "e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bb6": ["a4"],
    "e4 e5 Nf3 Nc6 Bc4 Nf6": ["Ng5"],
    "e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5": ["exd5"],
    # Danimarka Gambiti
    "e4 e5 d4 exd4": ["c3"],
    "e4 e5 d4 exd4 c3 dxc3": ["Bc4"],
    "e4 e5 d4 exd4 c3 dxc3 Bc4 cxb2": ["Bxb2"],
    "e4 e5 d4 exd4 c3 d5": ["exd5"],
    "e4 e5 d4 exd4 c3 Nf6": ["e5"],
    # Smith-Morra Gambiti
    "e4 c5": ["d4"],
    "e4 c5 d4 cxd4": ["c3"],
    "e4 c5 d4 cxd4 c3 dxc3": ["Nxc3"],
    "e4 c5 d4 cxd4 c3 dxc3 Nxc3 Nc6": ["Nf3"],
    "e4 c5 d4 cxd4 c3 dxc3 Nxc3 d6": ["Nf3"],
    "e4 c5 d4 cxd4 c3 dxc3 Nxc3 e6": ["Nf3"],
    "e4 c5 d4 cxd4 c3 Nf6": ["e5"],
    "e4 c5 d4 cxd4 c3 d5": ["exd5"],
    "e4 c5 d4 cxd4 c3 d3": ["Bxd3"],
    # ---------------- Siyah ----------------
    "d4": ["d5", "Nf6"],
    # Albin Karsi Gambiti
    "d4 d5 c4": ["e5"],
    "d4 d5 c4 e5 dxe5": ["d4"],
    "d4 d5 c4 e5 dxe5 d4 Nf3": ["Nc6"],
    "d4 d5 c4 e5 dxe5 d4 e3": ["Bb4+"],
    "d4 d5 c4 e5 dxe5 d4 a3": ["Nc6"],
    # Budapeste ve Benko Gambitleri
    "d4 Nf6 c4": ["e5", "c5"],
    "d4 Nf6 c4 e5 dxe5": ["Ng4"],
    "d4 Nf6 c4 e5 dxe5 Ng4 Nf3": ["Nc6"],
    "d4 Nf6 c4 e5 dxe5 Ng4 Bf4": ["Nc6"],
    "d4 Nf6 c4 e5 dxe5 Ng4 e4": ["Nxe5"],
    "d4 Nf6 c4 c5 d5": ["b5"],
    "d4 Nf6 c4 c5 d5 b5 cxb5": ["a6"],
    "d4 Nf6 c4 c5 d5 b5 cxb5 a6 bxa6": ["Bxa6"],
    "d4 Nf6 c4 c5 d5 b5 cxb5 a6 b6": ["e6"],
    # 1.e4'e karsi: Kral Gambiti gelirse kabul ya da Falkbeer
    "e4": ["e5"],
    "e4 e5 f4": ["exf4", "d5"],
    "e4 e5 f4 exf4 Nf3": ["g5"],
    "e4 e5 f4 exf4 Bc4": ["Nf6"],
    "e4 e5 f4 d5 exd5": ["e4"],
}

MAX_PLY = 24          # kitap en fazla ilk 12 hamle
MAX_LOSS_CP = 200     # Stockfish'e gore en iyi hamleden en fazla 2 piyon kayip


def wants_gambit() -> bool:
    return config.USE_GAMBITS and random.randrange(100) < config.GAMBIT_CHANCE


def _key(board: chess.Board) -> str | None:
    if board.root().fen() != chess.STARTING_FEN or len(board.move_stack) > MAX_PLY:
        return None
    replay = chess.Board()
    sans = []
    for move in board.move_stack:
        sans.append(replay.san(move))
        replay.push(move)
    return " ".join(sans)


def _loss_cp(board: chess.Board, move: chess.Move) -> int | None:
    """Hamlenin en iyiye gore kaybi (cp, sira gelen taraf icin). Motor yoksa None."""
    result = local_stockfish.compare(board, move, 0.4)
    if result is None:
        return None
    best, played = result
    return best - played


def choose(board: chess.Board, my_time_ms: int | None) -> chess.Move | None:
    key = _key(board)
    if key is None or key not in BOOK:
        return None
    options = []
    for san in BOOK[key]:
        try:
            options.append(board.parse_san(san))
        except ValueError:
            continue
    if not options:
        return None
    move = random.choice(options)
    if my_time_ms is None or my_time_ms > 10_000:
        loss = _loss_cp(board, move)
        if loss is not None and loss > MAX_LOSS_CP:
            log.info("Gambit hamlesi %s cok kotu (%s cp); kitaptan cikiliyor", board.san(move), loss)
            return None
    log.info("Gambit kitabi: %s (%s)", board.san(move), key or "baslangic")
    return move

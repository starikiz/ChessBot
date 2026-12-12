"""GaziHamle icin Stockfish hamle servisi (Hugging Face Space)."""
import json
import logging
import os
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import chess
import chess.engine

import hybrid
import maia

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("sf-api")

PORT = int(os.getenv("PORT", "7860"))
API_KEY = os.getenv("API_KEY", "").strip()
def cpu_limit() -> int:
    """Konteynere gercekten verilen cekirdek sayisi (os.cpu_count sunucunun tamamini gosterir)."""
    try:
        quota, period = open("/sys/fs/cgroup/cpu.max").read().split()[:2]
        if quota != "max":
            return max(1, int(int(quota) / int(period)))
    except Exception:  # noqa: BLE001
        pass
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except Exception:  # noqa: BLE001
        return 2


THREADS = int(os.getenv("SF_THREADS", "0")) or cpu_limit()
HASH_MB = int(os.getenv("SF_HASH_MB", "512"))
MAX_MOVETIME_MS = int(os.getenv("MAX_MOVETIME_MS", "30000"))
CANDIDATES = [os.getenv("STOCKFISH_PATH", ""), "/opt/stockfish/sf-avx2", "/opt/stockfish/sf-sse41-popcnt"]


def pick_binary() -> str:
    """Bu islemcide calisan ilk Stockfish surumunu secer."""
    for path in CANDIDATES:
        if not path or not os.path.isfile(path):
            continue
        try:
            out = subprocess.run([path], input="uci\nquit\n", capture_output=True, text=True, timeout=20)
            if "uciok" in out.stdout:
                return path
        except Exception as e:  # noqa: BLE001
            log.warning("%s calismadi: %s", path, e)
    raise SystemExit("Calisan Stockfish bulunamadi")


class Engine:
    def __init__(self):
        self.path = pick_binary()
        self.lock = threading.Lock()
        self.engine = None
        self.name = "?"
        self._start()

    def _start(self):
        self.engine = chess.engine.SimpleEngine.popen_uci(self.path)
        self.engine.configure({"Threads": THREADS, "Hash": HASH_MB})
        self.name = self.engine.id.get("name", self.path)
        log.info("%s hazir (%s, %s cekirdek, %s MB hash)", self.name, self.path, THREADS, HASH_MB)

    def _run(self, fn):
        """Motor uzerinde bir islem calistirir; motor coktuyse yeniden baslatir. Kilit disaridan tutulur."""
        for attempt in range(2):
            try:
                return fn(self.engine)
            except chess.engine.EngineError:
                raise
            except Exception as e:  # noqa: BLE001
                log.warning("Motor hatasi, yeniden baslatiliyor: %s", e)
                try:
                    self.engine.quit()
                except Exception:  # noqa: BLE001
                    pass
                self._start()
                if attempt:
                    raise

    def move(self, board: chess.Board, movetime_ms: int, depth: int | None):
        limit = chess.engine.Limit(time=movetime_ms / 1000, depth=depth)
        with self.lock:  # tek motor, istekler sirayla
            return self._run(lambda e: e.play(board, limit, info=chess.engine.INFO_ALL))

    def analyse(self, board: chess.Board, seconds: float, multipv: int = 1, root_moves=None):
        limit = chess.engine.Limit(time=max(0.02, seconds))
        return self._run(lambda e: e.analyse(board, limit, multipv=multipv, root_moves=root_moves))


ENGINE = Engine()
MAIA = maia.Maia()


def build_board(req: dict) -> chess.Board:
    """Pozisyonu hamle gecmisiyle kurar (start_fen + moves). Stockfish boylece uc kez tekrari
    bilir: ondeyken tekrardan kacinir, gerideyken tekrarla beraberligi kurtarabilir.
    Gecmis yoksa ya da tutmuyorsa sadece fen kullanilir."""
    fen = req["fen"]
    moves = req.get("moves")
    if moves:
        try:
            board = chess.Board(req.get("start_fen") or chess.STARTING_FEN)
            for uci in moves:
                board.push_uci(uci)
            if board.fen().split()[:4] == fen.split()[:4]:
                return board
            log.warning("Hamle gecmisi fen ile uyusmuyor; sadece fen kullaniliyor")
        except ValueError as e:
            log.warning("Hamle gecmisi okunamadi (%s); sadece fen kullaniliyor", e)
    return chess.Board(fen)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        return not API_KEY or self.headers.get("X-Api-Key") == API_KEY

    def do_GET(self):
        self._send(200, {"status": "ok", "engine": ENGINE.name, "threads": THREADS, "hash_mb": HASH_MB,
                         "maia": MAIA.status()})

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def do_POST(self):
        path = self.path.rstrip("/")
        if path not in ("/move", "/play"):
            return self._send(404, {"error": "not found"})
        if not self._authorized():
            return self._send(401, {"error": "unauthorized"})
        if path == "/play":
            return self._play()
        try:
            length = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(length) or b"{}")
            board = build_board(req)
            if not board.is_valid():
                raise ValueError("gecersiz pozisyon")
            movetime = max(10, min(MAX_MOVETIME_MS, int(req.get("movetime_ms", 2000))))
            depth = req.get("depth")
            depth = int(depth) if depth else None
        except Exception as e:  # noqa: BLE001
            return self._send(400, {"error": f"gecersiz istek: {e}"})
        if board.is_game_over():
            return self._send(400, {"error": "oyun bitmis"})

        t0 = time.monotonic()
        try:
            result = ENGINE.move(board, movetime, depth)
        except Exception as e:  # noqa: BLE001
            log.exception("Analiz hatasi")
            return self._send(500, {"error": str(e)})
        info = result.info
        score = info.get("score")
        white = score.white() if score else None
        self._send(200, {
            "move": result.move.uci() if result.move else None,
            "score_cp": white.score() if white is not None and not white.is_mate() else None,
            "mate": white.mate() if white is not None and white.is_mate() else None,
            "depth": info.get("depth"),
            "nodes": info.get("nodes"),
            "time_ms": int((time.monotonic() - t0) * 1000),
            "engine": ENGINE.name,
        })

    def _play(self):
        """Maia + Stockfish karma hamle secimi. Ayrinti: hybrid.py"""
        try:
            length = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(length) or b"{}")
            board = build_board(req)
            if not board.is_valid() or board.is_game_over():
                raise ValueError("gecersiz ya da bitmis pozisyon")
            opts = hybrid.Options(
                mode=req.get("mode", "maia"),
                maia_elo=int(req.get("maia_elo", 1900)),
                opp_elo=int(req.get("opp_elo", 1500)),
                threshold_cp=int(req.get("threshold_cp", 200)),
                movetime_ms=max(50, min(MAX_MOVETIME_MS, int(req.get("movetime_ms", 2000)))),
                speed=req.get("speed", "rapid"),
            )
        except Exception as e:  # noqa: BLE001
            return self._send(400, {"error": f"gecersiz istek: {e}"})
        t0 = time.monotonic()
        try:
            with ENGINE.lock:
                out = hybrid.choose(board, opts, ENGINE, MAIA)
        except Exception as e:  # noqa: BLE001
            log.exception("Karma secim hatasi")
            return self._send(500, {"error": str(e)})
        out["time_ms"] = int((time.monotonic() - t0) * 1000)
        out["engine"] = ENGINE.name
        log.info("play %s elo=%s esik=%s -> %s (%s)", opts.mode, opts.maia_elo, opts.threshold_cp,
                 out.get("move"), out.get("source"))
        self._send(200, out)

    def log_message(self, fmt, *args):
        log.info("%s %s", self.address_string(), fmt % args)


if __name__ == "__main__":
    log.info("Dinleniyor: 0.0.0.0:%s", PORT)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()

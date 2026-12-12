"""GHBot - Lichess bot ana dongusu."""
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import chess
import requests

from . import config
from .engine import choose_move
from . import messages

log = logging.getLogger("ghbot")


class Lichess:
    def __init__(self, token: str):
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "User-Agent": "GHBot"})
        self.base = config.LICHESS_URL

    def get(self, path, **kw):
        return self.s.get(self.base + path, timeout=kw.pop("timeout", 15), **kw)

    def post(self, path, **kw):
        for attempt in range(3):
            try:
                r = self.s.post(self.base + path, timeout=15, **kw)
                if r.status_code == 429:
                    log.warning("Lichess hiz siniri (429), 60 sn bekleniyor")
                    time.sleep(60)
                    continue
                return r
            except requests.RequestException as e:
                log.warning("POST %s hatasi: %s", path, e)
                time.sleep(1 + attempt)
        return None

    def stream(self, path):
        """ndjson akisini satir satir dondurur."""
        with self.s.get(self.base + path, stream=True, timeout=(15, 120)) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if line:
                    yield json.loads(line)

    def account(self):
        return self.get("/api/account").json()

    def accept(self, cid):
        return self.post(f"/api/challenge/{cid}/accept")

    def decline(self, cid, reason="generic"):
        return self.post(f"/api/challenge/{cid}/decline", data={"reason": reason})

    def move(self, gid, uci):
        return self.post(f"/api/bot/game/{gid}/move/{uci}")

    def chat(self, gid, text, room="player"):
        return self.post(f"/api/bot/game/{gid}/chat", data={"room": room, "text": text})


class Game(threading.Thread):
    def __init__(self, api: Lichess, game_id: str, my_id: str, on_end):
        super().__init__(daemon=True, name=f"game-{game_id}")
        self.api, self.game_id, self.my_id, self.on_end = api, game_id, my_id, on_end
        self.initial_fen = chess.STARTING_FEN
        self.is_white = True
        self.greeted = False

    def run(self):
        try:
            for _ in range(5):  # akis koparsa yeniden baglan
                try:
                    for event in self.api.stream(f"/api/bot/game/stream/{self.game_id}"):
                        if not self.handle(event):
                            return
                    return
                except requests.RequestException as e:
                    log.warning("[%s] oyun akisi koptu: %s", self.game_id, e)
                    time.sleep(2)
        finally:
            self.on_end(self.game_id)

    def handle(self, event) -> bool:
        t = event.get("type")
        if t == "gameFull":
            fen = event.get("initialFen", "startpos")
            self.initial_fen = chess.STARTING_FEN if fen in (None, "startpos") else fen
            self.is_white = event["white"].get("id") == self.my_id
            opp = event["black" if self.is_white else "white"]
            log.info("[%s] Oyun basladi: %s ile, ben %s", self.game_id,
                     opp.get("name") or opp.get("id") or "AI", "beyaz" if self.is_white else "siyah")
            # Bot yeniden baslarsa devam eden oyunda tekrar selam vermesin
            if not self.greeted and len(event["state"].get("moves", "").split()) < 2:
                self.api.chat(self.game_id, config.GREETING or messages.pick(messages.GREETINGS))
                self.greeted = True
            return self.on_state(event["state"])
        if t == "gameState":
            return self.on_state(event)
        return True

    def goodbye(self, status, winner) -> str:
        if status == "aborted":
            return messages.pick(messages.ABORTED)
        if not winner:
            return messages.pick(messages.DRAW)
        i_won = (winner == "white") == self.is_white
        return messages.pick(messages.WIN if i_won else messages.LOSS)

    def on_state(self, state) -> bool:
        status = state.get("status", "started")
        if status not in ("created", "started"):
            log.info("[%s] Oyun bitti: %s, kazanan: %s", self.game_id, status, state.get("winner", "-"))
            self.api.chat(self.game_id, config.GOODBYE or self.goodbye(status, state.get("winner")))
            return False

        board = chess.Board(self.initial_fen)
        for uci in state.get("moves", "").split():
            board.push_uci(uci)

        if board.turn != (chess.WHITE if self.is_white else chess.BLACK) or board.is_game_over():
            return True

        my_time = state.get("wtime" if self.is_white else "btime")
        move = choose_move(board, my_time)
        r = self.api.move(self.game_id, move.uci())
        if r is None or r.status_code != 200:
            log.error("[%s] Hamle gonderilemedi %s: %s", self.game_id, move.uci(),
                      None if r is None else r.text)
        return True


class Bot:
    def __init__(self):
        if not config.LICHESS_TOKEN:
            raise SystemExit("LICHESS_TOKEN ortam degiskeni ayarlanmamis!")
        self.api = Lichess(config.LICHESS_TOKEN)
        acc = self.api.account()
        if "id" not in acc:
            raise SystemExit(f"Token gecersiz: {acc}")
        self.my_id = acc["id"]
        self.username = acc["username"]
        if acc.get("title") != "BOT":
            log.warning("%s henuz BOT hesabi degil! README'deki 'upgrade' adimini uygulayin.", self.username)
        self.games: dict[str, Game] = {}
        self.lock = threading.Lock()

    def game_ended(self, gid):
        with self.lock:
            self.games.pop(gid, None)

    def start_game(self, gid):
        with self.lock:
            if gid in self.games:
                return
            g = Game(self.api, gid, self.my_id, self.game_ended)
            self.games[gid] = g
        g.start()

    def decide(self, ch) -> str | None:
        """Daveti reddetme sebebi; kabul icin None."""
        if ch["variant"]["key"] not in config.ALLOWED_VARIANTS:
            return "variant"
        if ch.get("speed") not in config.ALLOWED_SPEEDS:
            return "timeControl"
        if ch.get("rated") and not config.ACCEPT_RATED:
            return "casual"
        if not ch.get("rated") and not config.ACCEPT_CASUAL:
            return "rated"
        challenger = ch.get("challenger") or {}
        if challenger.get("title") == "BOT" and not config.ACCEPT_BOTS:
            return "noBot"
        with self.lock:
            if len(self.games) >= config.MAX_GAMES:
                return "later"
        return None

    def on_challenge(self, ch):
        cid = ch["id"]
        challenger = (ch.get("challenger") or {}).get("name", "?")
        if (ch.get("challenger") or {}).get("id") == self.my_id:
            return  # kendi gonderdigimiz davet
        reason = self.decide(ch)
        if reason:
            log.info("Davet reddedildi %s (%s): %s", cid, challenger, reason)
            self.api.decline(cid, reason)
        else:
            log.info("Davet kabul edildi %s (%s, %s)", cid, challenger, ch.get("speed"))
            self.api.accept(cid)

    def run(self):
        log.info("Bot calisiyor: %s", self.username)
        while True:
            try:
                for event in self.api.stream("/api/stream/event"):
                    t = event.get("type")
                    if t == "challenge":
                        self.on_challenge(event["challenge"])
                    elif t == "gameStart":
                        self.start_game(event["game"]["gameId"])
            except Exception as e:  # noqa: BLE001
                log.warning("Olay akisi koptu: %s - 5 sn sonra yeniden baglaniliyor", e)
                time.sleep(5)


class _Health(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"GHBot OK\n")

    def log_message(self, *args):
        pass


def start_health_server():
    try:
        srv = HTTPServer(("0.0.0.0", config.PORT), _Health)
    except OSError as e:
        log.warning("Saglik sunucusu baslatilamadi: %s", e)
        return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log.info("Saglik kontrolu: http://0.0.0.0:%s/", config.PORT)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    start_health_server()
    Bot().run()


if __name__ == "__main__":
    main()

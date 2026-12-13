"""GHBot - Lichess bot ana dongusu."""
import json
import logging
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import chess
import requests

from . import config
from . import local_stockfish
from .engine import choose_move
from . import messages
from .style import pick_style
from . import learning
from .matchmaker import Matchmaker

log = logging.getLogger("ghbot")


def retry_delay(error: Exception, default: float) -> float:
    """Lichess 429 (cok fazla istek) dondururse en az bir dakika beklenmeli."""
    response = getattr(error, "response", None)
    if response is not None and response.status_code == 429:
        return 60
    return default


class Lichess:
    def __init__(self, token: str):
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "User-Agent": "GHBot"})
        self.base = config.LICHESS_URL

    def get(self, path, **kw):
        return self.s.get(self.base + path, timeout=kw.pop("timeout", 15), **kw)

    def post(self, path, retry_429=True, **kw):
        """retry_429=False: 429 cevabi beklemeden dondurulur (cagiran kendisi geri cekilir)."""
        for attempt in range(3):
            try:
                r = self.s.post(self.base + path, timeout=15, **kw)
                if r.status_code == 429 and not retry_429:
                    return r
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

    def draw(self, gid, accept=True):
        return self.post(f"/api/bot/game/{gid}/draw/{'yes' if accept else 'no'}")

    def takeback(self, gid, accept=True):
        return self.post(f"/api/bot/game/{gid}/takeback/{'yes' if accept else 'no'}")


# Hamle yorumlari icin ayarlar
SWING = 2.0            # puan bu kadar piyon degisirse hamle "iyi/kotu" sayilir
DECIDED = 5.0          # oyun zaten bu kadar tek tarafliysa yorum yapma
MAX_COMMENTS = 4       # oyun basina en fazla yorum
COMMENT_GAP = 5        # iki yorum arasinda en az kac bot hamlesi
PIECE_VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def is_sacrifice(board: chess.Board, move: chess.Move) -> bool:
    """Hamle, alinabilecek bir tasi bilerek birakiyor mu (fedakarlik)?"""
    piece = board.piece_at(move.from_square)
    if piece is None or piece.piece_type in (chess.PAWN, chess.KING):
        return False
    captured = board.piece_at(move.to_square)
    gain = PIECE_VAL[captured.piece_type] if captured else 0
    if PIECE_VAL[piece.piece_type] - gain < 2:
        return False
    after = board.copy(stack=False)
    after.push(move)
    attackers = after.attackers(not piece.color, move.to_square)
    if not attackers:
        return False
    defenders = after.attackers(piece.color, move.to_square)
    cheapest = min(PIECE_VAL[after.piece_at(sq).piece_type] or 99 for sq in attackers)
    return not defenders or cheapest < PIECE_VAL[piece.piece_type]


class Game(threading.Thread):
    def __init__(self, api: Lichess, game_id: str, my_id: str, on_end):
        super().__init__(daemon=True, name=f"game-{game_id}")
        self.api, self.game_id, self.my_id, self.on_end = api, game_id, my_id, on_end
        self.initial_fen = chess.STARTING_FEN
        self.is_white = True
        self.style = None
        self.greeted = False
        # hamle yorumlari
        self.prev_score = None      # bir onceki bot hamlesindeki puan (bot bakis acisiyla)
        self.my_turns = 0
        self.comments = 0
        self.last_comment_turn = -100
        self.mate_announced = False
        # teklifler
        self.draw_answered = False
        self.takeback_answered = False

    def run(self):
        try:
            for _ in range(5):  # akis koparsa yeniden baglan
                try:
                    for event in self.api.stream(f"/api/bot/game/stream/{self.game_id}"):
                        if not self.handle(event):
                            return
                    return
                except requests.RequestException as e:
                    delay = retry_delay(e, 2)
                    log.warning("[%s] oyun akisi koptu: %s - %s sn sonra yeniden baglaniliyor",
                                self.game_id, e, delay)
                    time.sleep(delay)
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
            if config.USE_STYLE:
                bonus, note = 0, ""
                if opp.get("title") != "BOT" and opp.get("id"):
                    bonus, note = learning.opponent_bonus(self.api, self.my_id, opp["id"])
                self.style = pick_style(opp, bool(event.get("rated")), event.get("speed", "rapid"),
                                        bonus, note)
                log.info("[%s] Oyun tarzi: %s (maia %s, esik %s cp) - %s", self.game_id, self.style.mode,
                         self.style.maia_elo, self.style.threshold_cp, self.style.reason)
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

    def say(self, options):
        self.api.chat(self.game_id, messages.pick(options))

    def handle_offers(self, state) -> bool:
        """Rakibin beraberlik / geri alma tekliflerini once sohbete yazip kabul eder.
        Bir teklif kabul edildiyse True doner (bu durumda hamle yapilmaz)."""
        opp = "b" if self.is_white else "w"

        if state.get(f"{opp}draw"):
            if not self.draw_answered:
                self.draw_answered = True
                log.info("[%s] Beraberlik teklifi kabul ediliyor", self.game_id)
                self.say(messages.DRAW_OFFER)
                r = self.api.draw(self.game_id, True)
                return r is not None and r.status_code == 200
        else:
            self.draw_answered = False

        if state.get(f"{opp}takeback"):
            if not self.takeback_answered:
                self.takeback_answered = True
                log.info("[%s] Geri alma teklifi kabul ediliyor", self.game_id)
                self.say(messages.TAKEBACK_OFFER)
                r = self.api.takeback(self.game_id, True)
                if r is not None and r.status_code == 200:
                    self.prev_score = None  # pozisyon degisecek, eski puan gecersiz
                    return True
        else:
            self.takeback_answered = False
        return False

    def comment(self, board: chess.Board, result) -> None:
        """Puan degisimine gore hamleler hakkinda sohbete yorum yazar."""
        self.my_turns += 1
        if result.score is None:
            self.prev_score = None
            return
        sign = 1 if self.is_white else -1
        score = result.score * sign
        mate = result.mate * sign if result.mate is not None else None
        prev, self.prev_score = self.prev_score, score

        # Zorlayici mat bulduysak bir kere duyur (yorum sinirina takilmaz)
        if mate is not None and mate > 0 and not self.mate_announced:
            self.mate_announced = True
            self.say(messages.MATE_FOUND)
            return

        if self.comments >= MAX_COMMENTS or self.my_turns - self.last_comment_turn < COMMENT_GAP:
            return

        options = None
        if prev is not None and abs(prev) < DECIDED:
            delta = score - prev
            if delta >= SWING:
                options = messages.OPP_BLUNDER
            elif delta <= -SWING:
                # Beklenmedik dusus: ya rakip cok iyi oynadi ya bizim onceki hamlemiz kotuydu
                options = random.choice([messages.OPP_GOOD, messages.MY_BAD])
        if options is None and score >= 1.0 and is_sacrifice(board, result.move):
            options = messages.MY_GOOD

        if options:
            self.comments += 1
            self.last_comment_turn = self.my_turns
            self.say(options)

    def on_state(self, state) -> bool:
        status = state.get("status", "started")
        if status not in ("created", "started"):
            log.info("[%s] Oyun bitti: %s, kazanan: %s", self.game_id, status, state.get("winner", "-"))
            self.api.chat(self.game_id, config.GOODBYE or self.goodbye(status, state.get("winner")))
            return False

        if self.handle_offers(state):
            return True

        board = chess.Board(self.initial_fen)
        for uci in state.get("moves", "").split():
            board.push_uci(uci)

        if board.turn != (chess.WHITE if self.is_white else chess.BLACK) or board.is_game_over():
            return True

        my_time = state.get("wtime" if self.is_white else "btime")
        my_inc = state.get("winc" if self.is_white else "binc")
        result = choose_move(board, my_time, my_inc, self.style)
        r = self.api.move(self.game_id, result.move.uci())
        if r is None or r.status_code != 200:
            log.error("[%s] Hamle gonderilemedi %s: %s", self.game_id, result.move.uci(),
                      None if r is None else r.text)
            return True
        try:
            self.comment(board, result)
        except Exception as e:  # noqa: BLE001 - yorum hatasi oyunu bozmasin
            log.debug("Yorum hatasi: %s", e)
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
        self.matchmaker = Matchmaker(self) if config.AUTO_CHALLENGE else None

    def game_ended(self, gid):
        with self.lock:
            self.games.pop(gid, None)

    def prune_games(self) -> None:
        """Lichess'te artik oynanmayan ama listede kalan (akisi takilmis) oyunlari temizler."""
        with self.lock:
            old = [gid for gid, g in self.games.items()
                   if time.monotonic() - getattr(g, "started_at", 0) > 120]
        if not old:
            return
        try:
            playing = {g.get("gameId") for g in self.api.get("/api/account/playing").json().get("nowPlaying", [])}
        except Exception as e:  # noqa: BLE001
            log.debug("Oynanan oyunlar alinamadi: %s", e)
            return
        for gid in old:
            if gid not in playing:
                log.warning("[%s] Lichess'te bitmis ama listede kalmis; temizlendi", gid)
                self.game_ended(gid)

    def start_game(self, gid):
        with self.lock:
            if gid in self.games:
                return
            g = Game(self.api, gid, self.my_id, self.game_ended)
            g.started_at = time.monotonic()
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
            # Botlarla ayni anda tek mac: iki mac tek motoru paylasinca sure kaybediliyor
            if challenger.get("title") == "BOT" and self.games:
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
        if self.matchmaker:
            self.matchmaker.start()
        while True:
            try:
                for event in self.api.stream("/api/stream/event"):
                    t = event.get("type")
                    if t == "challenge":
                        self.on_challenge(event["challenge"])
                    elif t == "gameStart":
                        if self.matchmaker:
                            self.matchmaker.on_game_start(event.get("game"))
                        self.start_game(event["game"]["gameId"])
                    elif t == "gameFinish":
                        # Oyun akisi takili kalsa bile oyunu listeden dusur (eslestirme beklemesin)
                        gid = (event.get("game") or {}).get("gameId")
                        if gid:
                            self.game_ended(gid)
                    elif t == "challengeDeclined" and self.matchmaker:
                        self.matchmaker.on_declined(event.get("challenge") or {})
            except Exception as e:  # noqa: BLE001
                delay = retry_delay(e, 5)
                log.warning("Olay akisi koptu: %s - %s sn sonra yeniden baglaniliyor", e, delay)
                time.sleep(delay)


class _Health(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"GHBot OK\n")

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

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


def start_keepalive():
    """Botun kendi adresini ve Hugging Face Space'ini duzenli ziyaret ederek uyumalarini engeller."""
    from .engine import hf_headers

    targets = []
    if config.KEEPALIVE_URL:
        targets.append((config.KEEPALIVE_URL, {}))
    if config.HF_ENGINE_URL and config.HF_TOKEN:
        targets.append((config.HF_ENGINE_URL + "/", hf_headers()))
    if not targets:
        return

    def loop():
        while True:
            time.sleep(config.KEEPALIVE_MINUTES * 60)
            for url, headers in targets:
                try:
                    r = requests.get(url, headers=headers, timeout=60)
                    log.debug("Keepalive %s -> %s", url, r.status_code)
                except requests.RequestException as e:
                    log.warning("Keepalive hatasi (%s): %s", url, e)

    threading.Thread(target=loop, daemon=True, name="keepalive").start()
    for url, _ in targets:
        log.info("Uyku engelleme acik: %s her %s dakikada ziyaret edilecek", url, config.KEEPALIVE_MINUTES)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    start_health_server()
    start_keepalive()
    threading.Thread(target=local_stockfish.warm_up, daemon=True, name="sf-warmup").start()
    Bot().run()


if __name__ == "__main__":
    main()

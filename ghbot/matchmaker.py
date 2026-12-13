"""Bos kalinca cevrimici botlara otomatik puanli davet gonderir (GaziHamle'nin elo'su olussun diye)."""
import json
import logging
import random
import threading
import time

from . import config

log = logging.getLogger("ghbot.matchmaker")


class Matchmaker(threading.Thread):
    def __init__(self, bot):
        super().__init__(daemon=True, name="matchmaker")
        self.bot = bot
        self.last_challenged: dict[str, float] = {}   # bot id -> son davet zamani
        self.pending_until = 0.0                        # gonderilen davetin cevabi beklenirken
        self.pending_id: str | None = None              # cevap bekleyen davetin kimligi
        self.backoff = 600                              # 429 sonrasi bekleme (her seferinde 2 kat, en fazla 1 saat)
        self.paused_until = 0.0                         # hiz siniri vb. durumda bekleme
        self.pending_target: str | None = None          # cevap beklenen botun id'si
        self.friendly: set[str] = set()                 # davetimizi kabul etmis / bizimle oynamis botlar
        self.friendly_at = -1e9                         # oyun gecmisinin son okunmasi
        self.cold_until: dict[str, float] = {}          # reddeden/cevap vermeyen dost bot bir sure one alinmaz

    # Bot.run icindeki olay akisindan cagrilir
    def on_declined(self, challenge: dict) -> None:
        dest = (challenge.get("destUser") or {}).get("id")
        log.info("Otomatik davet reddedildi: %s (%s)", dest, challenge.get("declineReason", "-"))
        self.pending_until = 0.0
        self.pending_id = None
        self.pending_target = None
        if dest:
            self.cool(dest)
        self.rest()

    def on_game_start(self, game: dict | None = None) -> None:
        self.pending_until = 0.0
        self.pending_id = None
        self.pending_target = None
        opp = (game or {}).get("opponent") or {}
        if opp.get("id"):
            self.friendly.add(opp["id"])
            self.cold_until.pop(opp["id"], None)

    def cool(self, bot_id: str) -> None:
        """Dost bot davetimizi reddetti / cevapsiz birakti: bir sure onceligini kaybeder."""
        if bot_id in self.friendly:
            self.cold_until[bot_id] = time.monotonic() + config.AUTO_FRIENDLY_COOLDOWN

    def rest(self) -> None:
        """Reddedilen / cevapsiz davetten sonra bir sonraki davet icin bekleme."""
        self.paused_until = max(self.paused_until, time.monotonic() + config.AUTO_RETRY_WAIT)

    def cancel_pending(self) -> None:
        """Cevapsiz kalan davet iptal edilir; yoksa gec kabul edilip ikinci bir mac baslatabilir."""
        cid, self.pending_id = self.pending_id, None
        if not cid:
            return
        r = self.bot.api.post(f"/api/challenge/{cid}/cancel", retry_429=False)
        log.info("Cevapsiz davet iptal edildi: %s (%s)", cid, getattr(r, "status_code", "-"))
        if self.pending_target:
            self.cool(self.pending_target)
            self.pending_target = None

    def refresh_friendly(self) -> None:
        """Son oyunlardaki bot rakipler davet kabul ediyor demektir; saatte bir guncellenir."""
        if time.monotonic() - self.friendly_at < 3600:
            return
        self.friendly_at = time.monotonic()
        try:
            r = self.bot.api.get(f"/api/games/user/{self.bot.my_id}",
                                 params={"max": 200, "moves": "false"},
                                 headers={"Accept": "application/x-ndjson"}, timeout=30)
            r.raise_for_status()
        except Exception as e:  # noqa: BLE001
            log.warning("Oyun gecmisi alinamadi: %s", e)
            return
        for line in r.text.splitlines():
            if not line.strip():
                continue
            for side in json.loads(line).get("players", {}).values():
                user = side.get("user") or {}
                if user.get("title") == "BOT" and user.get("id") != self.bot.my_id:
                    self.friendly.add(user["id"])

    def order(self, candidates: list[dict]) -> list[dict]:
        """Deneme sirasi: AUTO_FRIENDLY_CHANCE ihtimalle once kabul eden (dost) bot,
        aksi halde yakin puanli diger botlardan rastgele biri; sonra digerleri karisik."""
        now = time.monotonic()
        friends = [b for b in candidates
                   if b["id"] in self.friendly and self.cold_until.get(b["id"], 0) < now][:5]
        others = [b for b in candidates if b not in friends][:10]
        random.shuffle(friends)
        random.shuffle(others)
        out = []
        while friends or others:
            use_friend = friends and (not others or random.randrange(100) < config.AUTO_FRIENDLY_CHANCE)
            out.append((friends if use_friend else others).pop(0))
        return out

    def run(self):
        log.info("Otomatik bot eslestirme acik: %s+%s (%%%s ihtimalle %s+%s), %s",
                 config.AUTO_CLOCK_LIMIT, config.AUTO_CLOCK_INC, config.AUTO_SLOW_CHANCE,
                 config.AUTO_SLOW_LIMIT, config.AUTO_SLOW_INC, "puanli" if config.AUTO_RATED else "puansiz")
        time.sleep(30)  # acilista mevcut oyunlarin baglanmasini bekle
        while True:
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001
                log.warning("Eslestirme hatasi: %s", e)
            time.sleep(config.AUTO_INTERVAL)

    def tick(self) -> None:
        now = time.monotonic()
        if now < self.paused_until or now < self.pending_until:
            return
        with self.bot.lock:
            busy = bool(self.bot.games)
        if busy:
            self.bot.prune_games()
            with self.bot.lock:
                busy = bool(self.bot.games)
        if busy:  # oyun varken yeni davet yok; insanlara yer kalsin
            self.pending_id = None
            return
        if self.pending_id:  # onceki davet cevapsiz kaldi: iptal et, biraz bekle
            self.cancel_pending()
            self.rest()
            return
        self.refresh_friendly()

        fast = (config.AUTO_CLOCK_LIMIT, config.AUTO_CLOCK_INC, config.AUTO_PERF)
        slow = (config.AUTO_SLOW_LIMIT, config.AUTO_SLOW_INC, config.AUTO_SLOW_PERF)
        tempos = [slow, fast] if random.randrange(100) < config.AUTO_SLOW_CHANCE else [fast]

        acc = self.bot.api.account()
        bots = self.fetch_online()
        for limit, inc, perf_name in tempos:  # yavas tempoya uygun bot yoksa hizliya don
            my_rating, provisional = self.my_rating(acc, perf_name)
            spread = config.AUTO_RATING_RANGE * (2 if provisional else 1)
            candidates = self.pick_bots(bots, my_rating, spread, perf_name)
            if candidates:
                pool = self.order(candidates)
                for target in pool[:config.AUTO_TRIES_PER_TICK]:  # rakibin gunluk siniri doluysa siradaki
                    if self.challenge(target, limit, inc, perf_name) != "skip":
                        return
                self.rest()
                return
            log.info("Uygun cevrimici bot yok (%s, puanim %s, -%s/+%s)", perf_name, my_rating,
                     spread, config.AUTO_MAX_ABOVE)

    @staticmethod
    def my_rating(acc: dict, perf_name: str) -> tuple[int, bool]:
        perfs = acc.get("perfs") or {}
        perf = perfs.get(perf_name) or {}
        if not perf.get("games"):  # bu tempoda hic oyun yoksa blitz puanini kullan
            perf = perfs.get(config.AUTO_PERF) or perf
        return int(perf.get("rating", 1500)), bool(perf.get("prov", True))

    def fetch_online(self) -> list[dict]:
        r = self.bot.api.get("/api/bot/online", params={"nb": 200}, timeout=30)
        r.raise_for_status()
        return [json.loads(line) for line in r.text.splitlines() if line.strip()]

    def pick_bots(self, bots: list[dict], my_rating: int, spread: int, perf_name: str) -> list[dict]:
        """Puani [benim - spread, benim + AUTO_MAX_ABOVE] arasindaki botlar; benim puanimin
        AUTO_TARGET_BELOW kadar altina en yakin olanlar once (biraz daha zayiflar tercih edilir)."""
        now = time.monotonic()
        target_rating = my_rating - config.AUTO_TARGET_BELOW
        out = []
        for b in bots:
            if b["id"] == self.bot.my_id or b.get("tosViolation") or b.get("disabled"):
                continue
            if now - self.last_challenged.get(b["id"], -1e9) < config.AUTO_SAME_BOT_COOLDOWN:
                continue
            perf = (b.get("perfs") or {}).get(perf_name) or {}
            if not perf or perf.get("prov") or perf.get("games", 0) < 50:
                continue  # yeni / belirsiz puanli botlari atla
            rating = perf["rating"]
            if my_rating - spread <= rating <= my_rating + config.AUTO_MAX_ABOVE:
                out.append((abs(rating - target_rating), b))
        out.sort(key=lambda x: x[0])
        return [b for _, b in out]

    def challenge(self, target: dict, limit: int, inc: int, perf_name: str) -> str:
        """"ok", "skip" (bu bota simdi davet atilamaz, baskasini dene) veya "stop" dondurur."""
        tid = target["id"]
        self.last_challenged[tid] = time.monotonic()
        rating = ((target.get("perfs") or {}).get(perf_name) or {}).get("rating")
        r = self.bot.api.post(f"/api/challenge/{tid}", retry_429=False, data={
            "rated": "true" if config.AUTO_RATED else "false",
            "clock.limit": limit,
            "clock.increment": inc,
            "color": "random",
            "variant": "standard",
        })
        if r is None:
            return "stop"
        if r.status_code == 200:
            log.info("Otomatik davet gonderildi: %s (%s %s), %s+%s%s", target.get("username", tid),
                     perf_name, rating, limit // 60, inc, " [dost]" if tid in self.friendly else "")
            self.pending_target = tid
            self.pending_until = time.monotonic() + 30
            self.backoff = 600
            try:
                self.pending_id = (r.json().get("challenge") or r.json()).get("id")
            except (ValueError, AttributeError):
                self.pending_id = None
            return "ok"
        if r.status_code == 429:
            # Hemen tekrar denemek siniri uzatir; her 429'da bekleme 2 katina cikar
            log.warning("Davet hiz siniri (429); %s dk bekleniyor", self.backoff // 60)
            self.paused_until = time.monotonic() + self.backoff
            self.backoff = min(self.backoff * 2, 3600)
            return "stop"
        text = r.text[:300]
        try:
            body = r.json()
        except ValueError:
            body = {}
        error = str(body.get("error", text))
        wait = int((body.get("ratelimit") or {}).get("seconds") or 3600)
        name = (target.get("username") or tid).lower()
        if body.get("ratelimit") and name in error.lower() and self.bot.my_id not in error.lower():
            # Sinir rakip botun: onu bekleme suresi boyunca atla, hemen baska bot dene
            log.info("%s bugunluk bot mac sinirinda; atlaniyor, baska bot deneniyor", target.get("username", tid))
            self.last_challenged[tid] = time.monotonic() + wait
            return "skip"
        log.warning("Davet gonderilemedi %s: %s %s", tid, r.status_code, text)
        if body.get("ratelimit") or "limit" in error.lower():  # bizim bot-bot oyun sinirimiz
            wait = min(wait, 6 * 3600)
            log.warning("Bot oyun siniri dolmus; %s dk bekleniyor", wait // 60)
            self.paused_until = time.monotonic() + wait
            return "stop"
        return "skip"

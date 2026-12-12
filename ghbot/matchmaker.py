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
        self.paused_until = 0.0                         # hiz siniri vb. durumda bekleme

    # Bot.run icindeki olay akisindan cagrilir
    def on_declined(self, challenge: dict) -> None:
        dest = (challenge.get("destUser") or {}).get("id")
        log.info("Otomatik davet reddedildi: %s (%s)", dest, challenge.get("declineReason", "-"))
        self.pending_until = 0.0

    def on_game_start(self) -> None:
        self.pending_until = 0.0

    def run(self):
        log.info("Otomatik bot eslestirme acik: %s+%s, %s", config.AUTO_CLOCK_LIMIT, config.AUTO_CLOCK_INC,
                 "puanli" if config.AUTO_RATED else "puansiz")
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
            if self.bot.games:  # oyun varken yeni davet yok; insanlara yer kalsin
                return

        my_rating, provisional = self.my_rating()
        spread = config.AUTO_RATING_RANGE * (2 if provisional else 1)
        candidates = self.online_bots(my_rating, spread)
        if not candidates:
            log.info("Uygun cevrimici bot yok (puanim %s +- %s)", my_rating, spread)
            return
        target = random.choice(candidates[:10])
        self.challenge(target)

    def my_rating(self) -> tuple[int, bool]:
        acc = self.bot.api.account()
        perf = (acc.get("perfs") or {}).get(config.AUTO_PERF) or {}
        return int(perf.get("rating", 1500)), bool(perf.get("prov", True))

    def online_bots(self, my_rating: int, spread: int) -> list[dict]:
        r = self.bot.api.get("/api/bot/online", params={"nb": 200}, timeout=30)
        r.raise_for_status()
        now = time.monotonic()
        out = []
        for line in r.text.splitlines():
            if not line.strip():
                continue
            b = json.loads(line)
            if b["id"] == self.bot.my_id or b.get("tosViolation") or b.get("disabled"):
                continue
            if now - self.last_challenged.get(b["id"], -1e9) < config.AUTO_SAME_BOT_COOLDOWN:
                continue
            perf = (b.get("perfs") or {}).get(config.AUTO_PERF) or {}
            if not perf or perf.get("prov") or perf.get("games", 0) < 50:
                continue  # yeni / belirsiz puanli botlari atla
            diff = abs(perf["rating"] - my_rating)
            if diff <= spread:
                out.append((diff, b))
        out.sort(key=lambda x: x[0])
        return [b for _, b in out]

    def challenge(self, target: dict) -> None:
        tid = target["id"]
        self.last_challenged[tid] = time.monotonic()
        rating = ((target.get("perfs") or {}).get(config.AUTO_PERF) or {}).get("rating")
        r = self.bot.api.post(f"/api/challenge/{tid}", data={
            "rated": "true" if config.AUTO_RATED else "false",
            "clock.limit": config.AUTO_CLOCK_LIMIT,
            "clock.increment": config.AUTO_CLOCK_INC,
            "color": "random",
            "variant": "standard",
        })
        if r is None:
            return
        if r.status_code == 200:
            log.info("Otomatik davet gonderildi: %s (%s)", target.get("username", tid), rating)
            self.pending_until = time.monotonic() + 30
        elif r.status_code == 429:
            log.warning("Davet hiz siniri (429); 10 dk bekleniyor")
            self.paused_until = time.monotonic() + 600
        else:
            text = r.text[:200]
            log.warning("Davet gonderilemedi %s: %s %s", tid, r.status_code, text)
            if "limit" in text.lower():  # Lichess'in bot-bot oyun siniri
                log.warning("Bot oyun siniri dolmus olabilir; 1 saat bekleniyor")
                self.paused_until = time.monotonic() + 3600

"""Maia-2: belirli seviyedeki bir insanin oynayacagi hamlelerin olasiliklari."""
import logging
import os
import threading

log = logging.getLogger("maia")

MODEL_DIR = os.getenv("MAIA_MODEL_DIR", "/opt/maia2")


class Maia:
    def __init__(self):
        self.models = {}
        self.prepared = None
        self.error = None
        self.lock = threading.Lock()
        try:
            import torch
            from maia2 import inference, model

            torch.set_num_threads(1)
            self._inference = inference
            self.prepared = inference.prepare()
            for kind in ("blitz", "rapid"):
                self.models[kind] = model.from_pretrained(type=kind, device="cpu", save_root=MODEL_DIR)
            log.info("Maia-2 hazir: %s", ", ".join(self.models))
        except Exception as e:  # noqa: BLE001 - Maia yoksa servis saf Stockfish ile calisir
            self.error = str(e)
            log.exception("Maia-2 yuklenemedi")

    def status(self) -> str:
        return "hazir" if self.models else f"yok ({self.error})"

    def probs(self, fen: str, elo_self: int, elo_oppo: int, speed: str) -> dict[str, float] | None:
        """{uci: olasilik} (buyukten kucuge). Maia yoksa None."""
        if not self.models:
            return None
        kind = "blitz" if speed in ("ultraBullet", "bullet", "blitz") else "rapid"
        m = self.models.get(kind) or next(iter(self.models.values()))
        with self.lock:
            probs, _ = self._inference.inference_each(m, self.prepared, fen, elo_self, elo_oppo)
        return dict(sorted(probs.items(), key=lambda kv: kv[1], reverse=True))

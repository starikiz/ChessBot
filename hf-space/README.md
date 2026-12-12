---
title: GaziHamle Stockfish
emoji: ♟️
colorFrom: gray
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

# GaziHamle Stockfish API

GaziHamle Lichess botu icin Stockfish 17.1 hamle servisi.

- `GET /` : durum (Stockfish ve Maia-2)
- `POST /move` : saf Stockfish. `{"fen": "...", "movetime_ms": 5000}` -> `{"move": "e2e4", "score_cp": 35, "mate": null, "depth": 30, ...}`
- `POST /play` : Maia-2 + Stockfish karma secim. `{"fen", "movetime_ms", "mode": "maia"|"stockfish", "maia_elo", "opp_elo", "threshold_cp", "speed"}`
  - `maia`: Maia hamleyi secer, Stockfish `threshold_cp`'den fazla kaybettiren hamleleri eler.
  - `stockfish`: Stockfish'in en iyiye `threshold_cp`'den yakin hamleleri arasindan Maia'nin en insansi buldugu secilir.

Puanlar beyaz bakis acisiyladir. `API_KEY` gizli degiskeni tanimliysa istekler `X-Api-Key` basligi ister.

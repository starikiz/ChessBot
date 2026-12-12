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

- `GET /` : durum
- `POST /move` : `{"fen": "...", "movetime_ms": 5000}` -> `{"move": "e2e4", "score_cp": 35, "mate": null, "depth": 30, ...}`

Puanlar beyaz bakis acisiyladir. `API_KEY` gizli degiskeni tanimliysa istekler `X-Api-Key` basligi ister.

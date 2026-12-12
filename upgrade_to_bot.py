"""Lichess hesabini BOT hesabina cevirir (GERI ALINAMAZ, hesapta hic oyun olmamali).

Kullanim:  LICHESS_TOKEN=lip_xxx python upgrade_to_bot.py
"""
import os
import sys

import requests

token = os.getenv("LICHESS_TOKEN")
if not token:
    sys.exit("LICHESS_TOKEN ayarlayin")
r = requests.post("https://lichess.org/api/bot/account/upgrade",
                  headers={"Authorization": f"Bearer {token}"}, timeout=15)
print(r.status_code, r.text)

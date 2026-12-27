"""Yereldeki veritabanını backups/ klasörüne yedekler.

Kullanım: python scripts/backup_db.py
"""

import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

target = ROOT / "backups" / f"{datetime.now():%Y-%m-%d_%H%M%S}.dump"
target.parent.mkdir(exist_ok=True)

command = ["docker", "compose", "exec", "-T", "db"]
command += ["pg_dump", "-U", "app", "--format=custom", "app"]
with target.open("wb") as file:
    result = subprocess.run(command, check=False, cwd=ROOT, stdout=file)

if result.returncode != 0:
    target.unlink()
    sys.exit("Yedek alınamadı. Veritabanı açık mı? (docker compose up -d)")
print(f"Yedek alındı: {target}")

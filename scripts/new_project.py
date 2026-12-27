"""Bu boilerplate'ten yeni bir proje klasörü açar.

Kullanım: python scripts/new_project.py D:\\repository\\yeni-proje
"""

import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = shutil.ignore_patterns(
    ".git",
    "env",
    ".env",
    "__pycache__",
    ".ruff_cache",
    "backups",
    "staticfiles",
    "tailwind.css",
    ".django_tailwind_cli",
    "media",
    "db.sqlite3*",
)

if len(sys.argv) != 2:
    sys.exit(__doc__)
target = Path(sys.argv[1]).resolve()
if target.exists():
    sys.exit(f"{target} zaten var, dokunmadım.")
if target.is_relative_to(ROOT):
    sys.exit("Yeni proje bu klasörün dışında olmalı.")

shutil.copytree(ROOT, target, ignore=SKIP)

text = (target / ".env.example").read_text(encoding="utf-8")
text = re.sub(r"(?m)^SITE_NAME=.*$", lambda _: f"SITE_NAME={target.name}", text)
text = re.sub(
    r"(?m)^SECRET_KEY=.*$", lambda _: f"SECRET_KEY={secrets.token_urlsafe(50)}", text
)
(target / ".env").write_text(text, encoding="utf-8")

subprocess.run(["git", "init", "--quiet"], cwd=target, check=True)
print(f"Hazır: {target}\nDevamı README.md içindeki 'İlk kurulum' bölümünde.")

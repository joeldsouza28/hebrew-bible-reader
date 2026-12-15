"""Run locally:  .venv/bin/python -m app [--port 8100] [--build]"""
import argparse
import subprocess
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent.parent

p = argparse.ArgumentParser(description="Hebrew Bible reader")
p.add_argument("--host", default="127.0.0.1")
p.add_argument("--port", type=int, default=8100)
p.add_argument("--build", action="store_true", help="rebuild site/ before starting (after changing static/ or data/)")
a = p.parse_args()

if a.build or not (ROOT / "site" / "api" / "config.json").exists():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_site.py")], check=True)

from app.main import app, mount_site  # noqa: E402

mount_site()
uvicorn.run(app, host=a.host, port=a.port)

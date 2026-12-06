"""Offline check: renders a demo Short without any API keys.
Run: python -m pytest agent/tests  (or simply: python agent/main.py --test)"""
import subprocess
import sys
from pathlib import Path

AGENT = Path(__file__).resolve().parents[1]


def test_demo_short_renders():
    subprocess.run([sys.executable, str(AGENT / "main.py"), "--test"], check=True)
    videos = sorted((AGENT / "output").glob("*test*/final.mp4"))
    assert videos, "no video was produced"
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", str(videos[-1])],
                           check=True, capture_output=True, text=True).stdout.strip()
    assert probe == "1080,1920"

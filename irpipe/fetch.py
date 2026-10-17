"""Find the current Inside Racing PDF on racing.com and download it if we don't have it.

The PDF link has an unpredictable id (IR-OCT26-FA-9169406.pdf), but the racing.com
homepage is server-rendered and always carries a link labelled "Inside Racing Calendar".
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import requests

UA = {"user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"}


def find_pdf_url(homepage: str, label: str) -> str:
    page = requests.get(homepage, headers=UA, timeout=30)
    page.raise_for_status()
    # Prefer the anchor carrying the label; fall back to any IR-<MON><YY> PDF link
    for m in re.finditer(r'<a\b[^>]*href="([^"]+\.pdf[^"]*)"[^>]*>(.*?)</a>', page.text, re.S | re.I):
        if label.lower() in m.group(0).lower():
            return html.unescape(m[1])
    m = re.search(r'https://[^"\']+/IR-[A-Z]{3}\d{2}[^"\']*\.pdf[^"\']*', page.text)
    if m:
        return html.unescape(m[0])
    raise RuntimeError(f"No '{label}' PDF link found on {homepage}")


def download(url: str, input_dir: Path) -> tuple[Path, bool]:
    """Download the PDF into input_dir. Returns (path, is_new). Skips if an identical file exists."""
    input_dir.mkdir(parents=True, exist_ok=True)
    head = requests.head(url, headers=UA, timeout=30, allow_redirects=True)
    head.raise_for_status()
    name = None
    cd = head.headers.get("Content-Disposition", "")
    m = re.search(r'filename="?([^";]+)"?', cd)
    if m:
        name = m[1].strip()
    if not name:
        name = url.split("?")[0].rsplit("/", 1)[-1]
    size = int(head.headers.get("Content-Length", 0))

    target = input_dir / name
    if target.exists() and (not size or target.stat().st_size == size):
        return target, False

    resp = requests.get(url, headers=UA, timeout=120)
    resp.raise_for_status()
    target.write_bytes(resp.content)
    return target, True

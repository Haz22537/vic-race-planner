"""Settings: config.toml (tracked in git) + config.local.toml (secrets, not tracked)."""
from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load() -> dict:
    cfg: dict = {}
    for name in ("config.toml", "config.local.toml"):
        p = ROOT / name
        if p.exists():
            cfg = _merge(cfg, tomllib.loads(p.read_text(encoding="utf-8")))
    paths = cfg.setdefault("paths", {})
    for key, default in {"input_dir": "data/input", "work_dir": "data/work", "output_dir": "data/output",
                         "db": "data/racing.db", "venues": "config/venues.csv", "web_data": "web/data"}.items():
        paths[key] = ROOT / paths.get(key, default)
    return cfg

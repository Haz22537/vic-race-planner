"""Command line.

    python -m irpipe run        fetch the latest issue (if new), rebuild everything, export
    python -m irpipe build      rebuild from the PDFs already in data/input (no download)
    python -m irpipe fetch      only check racing.com for a new issue and download it
    python -m irpipe publish    `run`, then commit the web data and push (GitHub Pages redeploys)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

from . import config, export, fetch, pipeline, store


def do_fetch(cfg) -> None:
    f = cfg["fetch"]
    url = fetch.find_pdf_url(f["homepage"], f["link_label"])
    path, is_new = fetch.download(url, cfg["paths"]["input_dir"])
    print(f"{'Downloaded new issue' if is_new else 'Already have'}: {path.name}\n  {url}")


def do_build(cfg) -> None:
    result = pipeline.build(cfg)
    paths = cfg["paths"]
    store.write_db(result, paths["db"])
    xlsx = paths["output_dir"] / "inside_racing_races.xlsx"
    changes = export.write_excel(result, xlsx)
    export.write_web_data(result, paths["web_data"])
    eid = result["editions"][-1]["edition_id"]
    report = export.change_report(result, changes, paths["output_dir"] / f"changes_{eid}.md")
    print()
    print(report)
    print(f"Database: {paths['db']}\nExcel:    {xlsx}\nWeb data: {paths['web_data']}")


def do_publish(cfg) -> None:
    """Commit the refreshed web data (and venue table) and push, which redeploys the site."""
    root = config.ROOT
    git = lambda *a: subprocess.run(["git", *a], cwd=root, check=True, capture_output=True, text=True)
    git("add", "web/data", "config/venues.csv")
    if not git("diff", "--cached", "--name-only").stdout.strip():
        print("Publish: data unchanged - nothing to push.")
        return
    meta = json.loads((cfg["paths"]["web_data"] / "meta.json").read_text(encoding="utf-8"))
    git("commit", "-m", f"Data update: {meta['latest_edition']} (built {meta['built_at'][:10]})")
    git("push")
    print("Publish: pushed - GitHub Pages will redeploy in a minute or two.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="irpipe", description="Inside Racing race planner pipeline")
    ap.add_argument("command", choices=["run", "build", "fetch", "publish"])
    args = ap.parse_args(argv)
    cfg = config.load()
    if args.command in ("run", "fetch", "publish"):
        try:
            do_fetch(cfg)
        except Exception as e:
            print(f"Fetch failed ({e}) - continuing with PDFs already held", file=sys.stderr)
    if args.command in ("run", "build", "publish"):
        do_build(cfg)
    if args.command == "publish":
        do_publish(cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

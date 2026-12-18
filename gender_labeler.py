#!/usr/bin/env python3
"""
Gender labeling tool for yearbook entries (default: 1972-1974).

Shows each person's row of the yearbook scan (their text block outlined in red,
with their photo beside it) and records the label you give with one keypress.

Run from a terminal:
    /opt/miniconda3/bin/python gender_labeler.py
then open http://localhost:8765 in a browser (it opens automatically).

Keys:  M = man   W = woman   U = unsure   X = not a person (junk entry)
       Z / Backspace / Left arrow = go back one   Right arrow = skip ahead

Every keypress is saved immediately to the output CSV, so you can stop at any
time (Ctrl+C in the terminal) and pick up where you left off next time.

Options:
    --years 1972 1973        label only these years (default: 1972 1973 1974)
    --out some/path.csv      where to save labels
    --port 8765              port for the local page
    --skip-house Radcliffe   leave out people listed in these houses
"""
import argparse
import io
import json
import threading
import webbrowser
from datetime import datetime
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw

DATA = Path(__file__).resolve().parent.parent / "data"
PEOPLE = DATA / "CSV output" / "archive" / "people.csv"   # relational_database output (was in "Final CSVs")
ENTRIES = DATA / "OCR output" / "all_entries.csv"
SCANS = DATA / "harvard yearbook scans"
DEFAULT_OUT = DATA / "Reference data" / "gender by inspection" / "gender_labels_photo.csv"

LABELS = {"m": "man", "w": "woman", "u": "unsure", "x": "not a person"}
METHOD = "photo and name, manual (labeler tool)"
DISPLAY_WIDTH = 1500

Image.MAX_IMAGE_PIXELS = None  # scans are large but trusted local files


# ---------------------------------------------------------------- data

def load_entries(years, skip_houses=()):
    """One row per person: id, year, name, and the text-block box on the scan."""
    people = pd.read_csv(PEOPLE, dtype={"id": str})
    people = people[people["year"].isin(years)].copy()
    if skip_houses:
        people = people[~people["house"].isin(skip_houses)]
    people["entry_number"] = people["entry_number"].astype("Int64")

    boxes = pd.read_csv(ENTRIES)
    boxes = boxes[boxes["year"].isin(years) & ~boxes["is_junk"].astype(bool)]
    boxes = boxes[["year", "image", "entry_number", "left", "top", "right", "bottom"]]
    boxes["entry_number"] = boxes["entry_number"].astype("Int64")

    merged = people.merge(boxes, on=["year", "image", "entry_number"], how="left")
    missing = merged["left"].isna().sum()
    if missing:
        print(f"Note: {missing} people have no box on the scan (manual entries); they will show their whole page.")
    merged = merged.sort_values(["year", "image", "entry_number"])
    return merged[["id", "year", "name", "image", "side", "left", "top", "right", "bottom"]]


def load_labels(out_path):
    if out_path.exists():
        df = pd.read_csv(out_path, dtype={"id": str})
        return {r["id"]: r for r in df.to_dict("records")}
    return {}


def save_labels(labels, out_path):
    df = pd.DataFrame(labels.values(), columns=["id", "year", "name", "gender", "gender_method", "labeled_at"])
    df = df.sort_values("id")
    tmp = out_path.with_suffix(".tmp")
    df.to_csv(tmp, index=False)
    tmp.replace(out_path)  # write-then-rename, so a crash never leaves half a file


# ---------------------------------------------------------------- images

_page_lock = threading.Lock()


@lru_cache(maxsize=4)
def load_page(year, image):
    return Image.open(SCANS / str(year) / f"{image}.png").convert("RGB")


def crop_entry(row):
    """The row of the half-page around this person's text block, block outlined."""
    with _page_lock:
        page = load_page(int(row["year"]), row["image"])
        W, H = page.size
        half = W // 2
        if pd.isna(row["left"]):
            # no box (manual entry): show the person's page of the spread (side L or R)
            x0, x1 = (half, W) if row.get("side") == "R" else (0, half)
            region = page.crop((x0, 0, x1, H))
            box = None
        else:
            left, top, right, bottom = (int(row[k]) for k in ("left", "top", "right", "bottom"))
            cx = (left + right) / 2
            x0, x1 = (0, half) if cx < half else (half, W)
            y0 = max(0, top - 300)
            y1 = min(H, top + max(bottom - top, 650) + 250)
            region = page.crop((x0, y0, x1, y1))
            box = (left - x0 - 15, top - y0 - 15, right - x0 + 15, bottom - y0 + 15)
        region = region.copy()

    draw = ImageDraw.Draw(region)
    if box:
        draw.rectangle(box, outline=(220, 30, 30), width=12)
    scale = DISPLAY_WIDTH / region.width
    region = region.resize((DISPLAY_WIDTH, int(region.height * scale)))
    buf = io.BytesIO()
    region.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


# ---------------------------------------------------------------- page

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Gender labeler</title>
<style>
  body { font-family: -apple-system, Helvetica, sans-serif; margin: 0; background: #f4f4f2; color: #222; }
  header { display: flex; gap: 24px; align-items: baseline; padding: 12px 20px; background: #fff; border-bottom: 1px solid #ddd; }
  #name { font-size: 22px; font-weight: 600; }
  #meta, #progress { color: #666; }
  #current { font-weight: 600; }
  main { padding: 12px 20px; text-align: center; }
  #crop { max-width: 100%; max-height: 72vh; border: 1px solid #ccc; background: #fff; }
  .buttons { margin: 12px 0; display: flex; gap: 10px; justify-content: center; }
  button { font-size: 18px; padding: 10px 22px; border-radius: 8px; border: 1px solid #bbb; background: #fff; cursor: pointer; }
  button:hover { background: #eee; }
  .keys { color: #777; font-size: 14px; }
  #saved { color: #2a7d2a; min-height: 1.2em; }
</style></head>
<body>
<header>
  <span id="name">Loading…</span>
  <span id="meta"></span>
  <span id="progress"></span>
  <span id="current"></span>
</header>
<main>
  <img id="crop" alt="scan crop">
  <div class="buttons">
    <button data-k="m">Man (M)</button>
    <button data-k="w">Woman (W)</button>
    <button data-k="u">Unsure (U)</button>
    <button data-k="x">Not a person (X)</button>
  </div>
  <div class="keys">Z / Backspace / ← go back · → skip · the person is the entry outlined in red; their photo is beside it</div>
  <div id="saved"></div>
</main>
<script>
const NAMES = {m: "man", w: "woman", u: "unsure", x: "not a person"};
let entries = [], idx = 0;

async function init() {
  entries = await (await fetch("/api/entries")).json();
  idx = entries.findIndex(e => !e.gender);
  if (idx === -1) idx = entries.length;
  show();
}

function show() {
  const done = entries.filter(e => e.gender).length;
  document.getElementById("progress").textContent = `${done} / ${entries.length} labeled`;
  if (idx >= entries.length) {
    document.getElementById("name").textContent = "All done. Every entry has a label.";
    document.getElementById("meta").textContent = "";
    document.getElementById("current").textContent = "";
    document.getElementById("crop").removeAttribute("src");
    return;
  }
  const e = entries[idx];
  document.getElementById("name").textContent = e.name || "(no name)";
  document.getElementById("meta").textContent = `${e.id} · #${idx + 1}`;
  document.getElementById("current").textContent =
    (e.no_box ? "NO OUTLINE: find this name on the page. " : "") + (e.gender ? `current label: ${e.gender}` : "");
  document.getElementById("crop").src = `/crop/${e.id}.jpg`;
  for (let j = 1; j <= 3; j++) {          // preload the next few crops
    if (entries[idx + j]) new Image().src = `/crop/${entries[idx + j].id}.jpg`;
  }
}

async function label(k) {
  if (idx >= entries.length) return;
  const e = entries[idx];
  const res = await fetch("/api/label", {method: "POST", headers: {"Content-Type": "application/json"},
                                         body: JSON.stringify({id: e.id, key: k})});
  if (!res.ok) { document.getElementById("saved").textContent = "Save failed. Check the terminal."; return; }
  e.gender = NAMES[k];
  document.getElementById("saved").textContent = `saved ${e.id} as ${e.gender}`;
  idx++;
  show();
}

document.addEventListener("keydown", ev => {
  if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
  const k = ev.key.toLowerCase();
  if (k in NAMES) { ev.preventDefault(); label(k); }
  else if (k === "z" || k === "backspace" || k === "arrowleft") { ev.preventDefault(); if (idx > 0) { idx--; show(); } }
  else if (k === "arrowright") { ev.preventDefault(); if (idx < entries.length) { idx++; show(); } }
});
document.querySelectorAll("button[data-k]").forEach(b => b.addEventListener("click", () => label(b.dataset.k)));
init();
</script>
</body></html>
"""


# ---------------------------------------------------------------- server

def make_handler(entries, labels, out_path):
    by_id = {r["id"]: r for r in entries.to_dict("records")}
    save_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # keep the terminal quiet

        def send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.send(200, PAGE.encode(), "text/html; charset=utf-8")
            elif self.path == "/api/entries":
                data = [{"id": r["id"], "name": r["name"] if isinstance(r["name"], str) else "",
                         "gender": labels.get(r["id"], {}).get("gender"),
                         "no_box": bool(pd.isna(r["left"]))}
                        for r in entries.to_dict("records")]
                self.send(200, json.dumps(data).encode(), "application/json")
            elif self.path.startswith("/crop/") and self.path.endswith(".jpg"):
                pid = self.path[len("/crop/"):-len(".jpg")]
                if pid not in by_id:
                    self.send(404, b"unknown id", "text/plain")
                    return
                try:
                    self.send(200, crop_entry(by_id[pid]), "image/jpeg")
                except Exception as e:  # missing scan etc.
                    print(f"Could not crop {pid}: {e}")
                    self.send(500, str(e).encode(), "text/plain")
            else:
                self.send(404, b"not found", "text/plain")

        def do_POST(self):
            if self.path != "/api/label":
                self.send(404, b"not found", "text/plain")
                return
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            pid, key = body.get("id"), body.get("key")
            if pid not in by_id or key not in LABELS:
                self.send(400, b"bad label", "text/plain")
                return
            r = by_id[pid]
            with save_lock:
                labels[pid] = {"id": pid, "year": int(r["year"]), "name": r["name"],
                               "gender": LABELS[key], "gender_method": METHOD,
                               "labeled_at": datetime.now().isoformat(timespec="seconds")}
                save_labels(labels, out_path)
            self.send(200, b"ok", "text/plain")

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", type=int, nargs="+", default=[1972, 1973, 1974])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--skip-house", nargs="+", default=[], help="leave out people in these houses")
    args = ap.parse_args()

    entries = load_entries(args.years, args.skip_house)
    labels = load_labels(args.out)
    done = sum(1 for pid in entries["id"] if pid in labels)
    print(f"{len(entries)} people in {args.years}; {done} already labeled.")
    print(f"Saving to: {args.out}")

    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(entries, labels, args.out))
    url = f"http://localhost:{args.port}"
    print(f"Open {url}   (Ctrl+C here to stop; progress is saved after every keypress)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. Labels are saved.")


if __name__ == "__main__":
    main()

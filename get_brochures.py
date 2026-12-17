#!/usr/bin/env python3
"""Download BMW sales brochure PDFs from public websites.

  python3 get_brochures.py --list    show what would be downloaded
  python3 get_brochures.py           download into ./brochures

Files already in brochures, or in any folder inside it (Extras and its sub-folders
included), are not downloaded again, even if keep_best.py --rename has renamed them:
every download is noted in brochures/downloaded.txt. Run keep_best.py afterwards.

Edit the settings below to add models or websites (see README.md).
"""
import argparse
import glob
import json
import re
import shutil
import subprocess
import time
from html import unescape
from pathlib import Path
from urllib.parse import quote, unquote, urlencode, urljoin, urlsplit

# ---------------------------------------------------------------- settings

# Extra model names to search archive.org for, on top of "BMW brochure".
MODELS = ["e3", "e9", "e12", "e21", "e23", "e24", "e28", "e30", "e31", "e32", "e34", "e36", "e38",
          "e39", "e46", "e60", "e65", "e90", "f10", "f30", "f80", "g20", "g80", "z1", "z3", "z4",
          "z8", "m1", "m2", "m3", "m4", "m5", "m6", "x1", "x3", "x4", "x5", "x6", "i3", "i8",
          "1 series", "7 series", "8 series", "2002", "1602", "isetta", "new six"]

# Web pages that link to PDFs.
#   start    first page to read
#   follow   regex for more pages to read from links, or None
#   english  True: only take files whose name says English (US, UK, AUS, INT ...)
#            False: take everything except names marked as another language
SITES = [
    {"start": "https://www.auto-brochures.com/bmw.html", "follow": None, "english": True},
    {"start": "https://xr793.com/bmw-2000-2009",
     "follow": r"https://xr793\.com/bmw[\w-]*/?$", "english": False},
    {"start": "https://autocatalogarchive.com/bmw/?page_id=16551", "follow": None, "english": True},
]

# Single PDFs you know about: "file name": "address"
DIRECT = {
    "BMW E38 7 Series 2000 USA.pdf":
        "https://www.e38registry.org/wp-content/uploads/2021/08/2000-E38-Brochure-USA.pdf",
}

# Titles containing these are not sales brochures.
SKIP = re.compile(r"manual|handbook|repair|workshop|service|training|wiring|parts|accessor|"
                  r"price.?list|press|merchandise|tuning|kamei|zender|hartge", re.I)

MIN_FREE_GB = 10      # stop before the disk gets this full
PAUSE_SECONDS = 1     # wait between downloads, to be kind to the websites

# ---------------------------------------------------------------- code

CURL = ["curl", "-fsSL", "--retry", "3", "--connect-timeout", "30",
        "--proto", "=https", "--proto-redir", "=https"]
ENGLISH = re.compile(r"(?<![A-Za-z])(USA|US|UK|GB|AUS|AU|CAN|NZ|EN|ENG|INT|int|English)(?![A-Za-z])")
FOREIGN = re.compile(r"(?<![A-Za-z])(CN|DE|GER|Germany|JP|FR|France|IT|ES|NL|SE|RU|KR|TH|PL|PT|"
                     r"DK|FI|NO|CH|AT|BE|BR)(?![A-Za-z])")


def fetch(url):
    return subprocess.check_output(CURL + [url]).decode("utf-8", "replace")


def safe(name):
    return re.sub(r"[^\w .-]+", " ", str(name)).strip(" .")[:120] or "brochure"


def from_website(site):
    """Yield (file name, address) for the PDFs linked from one website."""
    host = urlsplit(site["start"]).netloc.removeprefix("www.")
    queue, seen, found = [site["start"]], set(), {}
    while queue and len(seen) < 20:
        page_url = queue.pop(0)
        seen.add(page_url)
        for href in re.findall(r"""href\s*=\s*["']([^"']+)["']""", fetch(page_url), re.I):
            url = urljoin(page_url, unescape(href))
            parts = urlsplit(url)
            if parts.netloc.removeprefix("www.") != host:
                continue
            path = unquote(parts.path)
            if path.lower().endswith(".pdf"):
                name = path.rsplit("/", 1)[-1][:-4]
                wanted = ENGLISH.search(name) if site["english"] else not FOREIGN.search(name)
                if wanted and "bmw" in name.lower() and not SKIP.search(name):
                    found[f"{safe(name)}.pdf"] = f"https://{parts.netloc}{quote(path)}"
            elif site["follow"] and re.match(site["follow"], url) and url not in seen | set(queue):
                queue.append(url)
        time.sleep(PAUSE_SECONDS)
    yield from sorted(found.items())


def archive_items():
    """Search archive.org and return the English items."""
    def search(query):
        args = [("q", query + " AND mediatype:texts"), ("rows", 1000), ("output", "json")]
        args += [("fl[]", field) for field in ("identifier", "title", "language")]
        return json.loads(fetch("https://archive.org/advancedsearch.php?" + urlencode(args)))["response"]["docs"]

    names = " OR ".join(f'"{m}"' for m in MODELS)
    docs = search("title:(bmw brochure)")
    docs += search(f"title:bmw AND title:({names}) AND title:(brochure OR catalogue OR catalog)")

    for item in {d["identifier"]: d for d in docs}.values():
        text = f"{item['identifier']} {item.get('title', '')}"
        if SKIP.search(text) or re.search(r"bmw-\d-serie_", text):   # Dutch/German uploads
            continue
        lang = item.get("language")
        if lang:
            langs = lang if isinstance(lang, list) else [lang]
            if not any(l.strip().lower() in ("english", "eng", "en") for l in langs):
                continue
        elif not re.search(r"(?<![a-z])(usa|us|uk|aus|australia|canada|english)(?![a-z])", text.lower()):
            continue
        yield item


def from_archive(item):
    """Yield (file name, address) for one archive.org item."""
    ident = item["identifier"]
    files = json.loads(fetch(f"https://archive.org/metadata/{quote(ident)}"))["files"]
    pdfs = [f for f in files if f["name"].lower().endswith(".pdf")]
    pdfs = [f for f in pdfs if f.get("source") == "original"] or pdfs
    for number, f in enumerate(pdfs, 1):
        suffix = f" {number}" if len(pdfs) > 1 else ""
        name = f"{safe(item.get('title', ident))} - {safe(ident)[:40]}{suffix}.pdf"
        yield name, f"https://archive.org/download/{quote(ident)}/{quote(f['name'])}"


def download(url, dest):
    part = dest.with_name(dest.name + ".part")
    try:
        subprocess.check_call(CURL + ["-o", str(part), url])
        with open(part, "rb") as f:
            if f.read(5) != b"%PDF-":
                raise ValueError("not a PDF")
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 2048))
            if b"%%EOF" not in f.read():
                raise ValueError("incomplete download")
        part.rename(dest)
    finally:
        part.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent / "brochures")
    parser.add_argument("--list", action="store_true", help="show files without downloading")
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    failed = []

    notes = args.folder / "downloaded.txt"
    # Names of files fetched before, so a renamed file is not downloaded again. A
    # rename_log.txt written by hand or by older tools ("new <-  old" per line) counts too.
    earlier = set(notes.read_text(errors="replace").splitlines()) if notes.exists() else set()
    old_log = args.folder / "rename_log.txt"
    if old_log.exists():
        for line in old_log.read_text(errors="replace").splitlines():
            if "<-" in line:
                earlier.add(line.split("<-", 1)[1].strip())

    def have(name):
        """Already downloaded? Looks in brochures and every folder inside it (Extras too),
        and in the list of earlier downloads."""
        return name in earlier or any(args.folder.rglob(glob.escape(name)))

    def handle(label, files):
        print(f"\n== {label}", flush=True)
        try:
            for name, url in files:
                dest = args.folder / name
                if have(name):
                    continue
                print(name, flush=True)
                if args.list:
                    continue
                if shutil.disk_usage(args.folder).free < MIN_FREE_GB * 1024**3:
                    raise SystemExit(f"Stopping: less than {MIN_FREE_GB} GB free.")
                try:
                    download(url, dest)
                    with open(notes, "a") as f:
                        f.write(name + "\n")
                except Exception as error:
                    failed.append(f"{name}: {error}")
                time.sleep(PAUSE_SECONDS)
        except Exception as error:
            failed.append(f"{label}: {error}")

    for site in SITES:
        handle(urlsplit(site["start"]).netloc, from_website(site))
    handle("direct links", DIRECT.items())
    try:
        for item in archive_items():
            handle(f"archive.org: {item['identifier']}", from_archive(item))
    except Exception as error:
        failed.append(f"archive.org search: {error}")

    print(f"\nDone. Files are in {args.folder}")
    if failed:
        print("Problems:", *failed, sep="\n  ")


if __name__ == "__main__":
    main()

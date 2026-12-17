#!/usr/bin/env python3
"""Keep one brochure for each BMW model and generation.

  python3 keep_best.py            preview only, nothing moves
  python3 keep_best.py --move     keep the best of each group in a folder for its model
                                  (3 Series, M3, X5 ...), spares into
                                  brochures/Extras/<model and generation>/
  python3 keep_best.py --rename   with --move: also rename kept files to
                                  "1985 BMW 3 Series E30 US.pdf", so every folder
                                  lists oldest first
  python3 keep_best.py --flat     keep everything in one folder, no model folders
  python3 keep_best.py --sheets   also make cover-and-inside-page pictures of each
                                  group's candidates in brochures/_previews/ so you
                                  can pick the best-looking one yourself

How a group's brochure is chosen:
  1. Files in another language (German, Dutch, French, Spanish) are set aside.
  2. Exact duplicates count once. If one file is filed under two cars, it goes to
     the car whose name appears most in its text. If a file name says 2005 but the
     text inside is all about 2008, it is filed as 2008.
  3. Most pages wins, then the largest file. A scan with no text is passed over
     if a searchable file of at least a third of its length exists.
  4. A file named in brochures/pinned.txt (one file name per line) always stays.

Nothing is ever deleted, and the spares can be moved back by hand.
"""
import argparse
import hashlib
import re
import shutil
import subprocess
from pathlib import Path

# model -> (first model year, generation code), oldest first
GENERATIONS = {
    "1 Series": [(2004, "E87"), (2012, "F20")],
    "2 Series": [(2014, "F22"), (2022, "G42")],
    "3 Series": [(1975, "E21"), (1984, "E30"), (1992, "E36"), (1999, "E46"), (2006, "E90"),
                 (2012, "F30"), (2019, "G20")],
    "4 Series": [(2014, "F32"), (2021, "G22")],
    "5 Series": [(1972, "E12"), (1982, "E28"), (1989, "E34"), (1997, "E39"), (2004, "E60"),
                 (2011, "F10"), (2017, "G30")],
    "6 Series": [(1976, "E24"), (2004, "E63"), (2012, "F12"), (2019, "G32")],
    "7 Series": [(1977, "E23"), (1987, "E32"), (1995, "E38"), (2002, "E65"), (2009, "F01"), (2016, "G11")],
    "8 Series": [(1989, "E31"), (2019, "G15")],
    "M2": [(2016, "F87")],
    "M3": [(1986, "E30"), (1992, "E36"), (2001, "E46"), (2008, "E90"), (2015, "F80"), (2021, "G80")],
    "M4": [(2015, "F82"), (2021, "G82")],
    "M5": [(1985, "E28"), (1989, "E34"), (1999, "E39"), (2005, "E60"), (2012, "F10"), (2018, "F90")],
    "M6": [(2005, "E63"), (2013, "F12")],
    "X1": [(2010, "E84"), (2016, "F48")],
    "X2": [(2018, "F39")],
    "X3": [(2004, "E83"), (2011, "F25"), (2018, "G01")],
    "X4": [(2015, "F26"), (2018, "G02")],
    "X5": [(2000, "E53"), (2007, "E70"), (2014, "F15"), (2019, "G05")],
    "X6": [(2008, "E71"), (2015, "F16")],
    "X5 M": [(2010, "E70"), (2015, "F85")],
    "Z3": [(1996, "E36")],
    "Z4": [(2003, "E85"), (2009, "E89"), (2019, "G29")],
    "Z4 M": [(2006, "E85")],
    "Z8": [(1999, "E52")],
    "i3": [(2014, "I01")],
    "i8": [(2014, "I12")],
}

# Checked first, in order: cars the year table cannot work out. (pattern, group name)
# A group of None means "not one car: leave it alone".
SPECIAL = [
    (r"accessor|model range|full ?line|x ?line|lineup", None),
    (r"isetta", "Isetta"),
    (r"new ?six.*coupe", "3.0 CS coupe"),
    (r"new ?six|bavaria", "New Six sedan"),
    (r"\bm6 ?(gt|gran)", "M6 Gran Coupe"),               # a different car to the M6 coupe
    (r"\b2002 19\d\d|\bus 2002\b|\bbmw 2002\b(?! ?(tii|ti|turbo))", "2002"),   # its own brochure
    (r"\b(1502|1602|1802)\b|\b2002 ?(tii|ti|turbo)\b|us 02 |\b02 series", "02 Series"),
    (r"1 ?series ?(coupe|convertible)", "1 Series E87"),    # 2012-13 coupes are still the E82/E88
    (r"alpina", None),
    (r"3 ?series ?gt", "3 Series GT"),
    (r"4 ?series ?(gt|gran)", "4 Series Gran Coupe"),         # filed as "4 Series GT" on some sites
    (r"5 ?series ?g(t|ran ?tur)", "5 Series GT"),
    (r"gran ?coupe", None),
]

# Common words, used to spot brochures that are not in English.
ENGLISH_WORDS = set("the and with for your that this are from".split())
OTHER_WORDS = set("und der die das nicht mit für ist ein auf von het een voor niet zijn "
                  "le la les des pour avec dans est que el los las para con por".split())


def group_of(name):
    """Return the group a file competes in, or None to leave it alone."""
    text = re.sub(r"[_-]+", " ", name)
    for pattern, group in SPECIAL:
        if re.search(pattern, text, re.I):
            return group
    year = re.search(r"(?<!\d)(19[5-9]\d|20[0-4]\d)(?!\d)", text)
    if not year:
        return None
    if re.search(r"X[56] ?M(?![a-z])", text):
        model = "X5 M"              # the X5 M and X6 M share brochures
    elif match := re.search(r"Z4 ?M(?![a-z])", text):
        model = "Z4 M"
    elif match := re.search(r"\b(M[23456]|X[1-6]|Z[348]|i[38])", text, re.I):
        model = match.group(1)
        model = model.lower() if model[0] in "iI" else model.upper()
    elif match := re.search(r"\b([1-8]) ?series", text, re.I):
        model = f"{match.group(1)} Series"
    elif match := re.search(r"\bE ?(12|28|34|39|30|36|46|24|31|23|32|38)\b", text, re.I):
        model = {"12": "5", "28": "5", "34": "5", "39": "5", "30": "3", "36": "3", "46": "3",
                 "24": "6", "31": "8", "23": "7", "32": "7", "38": "7"}[match.group(1)] + " Series"
    else:
        return None
    codes = [code for start, code in GENERATIONS.get(model, []) if int(year.group()) >= start]
    return f"{model} {codes[-1]}" if codes else None


def family(group):
    """The model folder a group lives in: 'M3 E46' -> 'M3', '3 Series GT' -> '3 Series'."""
    if group is None:
        return "Range and other"
    if group in ("02 Series", "2002"):
        return "2002 and 02"
    if group in ("New Six sedan", "3.0 CS coupe"):
        return "New Six"
    if group in ("i3 I01", "i8 I12"):
        return "i Cars"
    if group.startswith("M6 Gran"):
        return "M6"
    for suffix in (" Gran Coupe", " GT"):
        if group.endswith(suffix):
            return group[:-len(suffix)]
    return re.sub(r" [EFGI]\d{2}$", "", group)


def region_of(name):
    """US, UK, INT ... if the file name says so."""
    found = re.search(r"(?<![A-Za-z])(USA|US|UK|AUS|CAN|Canada|INT)(?![A-Za-z])", name, re.I)
    if not found:
        return ""
    return {"usa": "US", "canada": "Canada"}.get(found.group(1).lower(), found.group(1).upper())


def folder_name(group):
    """Name of the Extras sub-folder for a group."""
    return "Range and other" if group is None else group.replace("/", "-")


def look_at(path):
    """Read a PDF: page count, whether it has text, and whether it is in English.

    Uses poppler (pdfinfo, pdftotext) if installed, else pypdf, else gives up
    politely and the file is judged by size alone.
    """
    pages, text = 0, ""
    try:
        if shutil.which("pdfinfo") and shutil.which("pdftotext"):
            out = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True,
                                 errors="replace", timeout=60).stdout
            found = re.search(r"^Pages:\s+(\d+)", out, re.M)
            pages = int(found.group(1)) if found else 0
            text = subprocess.run(["pdftotext", "-l", "15", str(path), "-"], capture_output=True,
                                  text=True, errors="replace", timeout=120).stdout
        else:
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            pages = len(reader.pages)
            text = " ".join((page.extract_text() or "") for page in reader.pages[:15])
    except Exception:
        pass
    words = re.findall(r"[a-zà-ü]+", text.lower())
    english = sum(w in ENGLISH_WORDS for w in words)
    other = sum(w in OTHER_WORDS for w in words)
    years = re.findall(r"(?<!\d)((?:19[5-9]|20[0-4])\d)(?!\d)", text)
    common = max(set(years), key=years.count) if years else None
    return {
        "pages": pages,
        "text": text.lower(),
        "has_text": len(re.sub(r"\s", "", text)) >= 100 * max(1, min(pages, 15)),
        "foreign": other >= 30 and other > 3 * english,
        "year": int(common) if common and years.count(common) >= 3 else None,
    }


def fingerprint(path):
    """Cheap way to spot identical files: size plus the start and end of the file."""
    size = path.stat().st_size
    digest = hashlib.sha1(str(size).encode())
    with open(path, "rb") as f:
        digest.update(f.read(262144))
        f.seek(max(0, size - 262144))
        digest.update(f.read())
    return digest.hexdigest()


def contact_sheet(files, info, target):
    """Save a picture of the cover and two inside pages of up to four files."""
    from PIL import Image, ImageDraw
    rows = []
    for letter, path in zip("ABCD", files):
        pages = info[path]["pages"] or 1
        images = []
        for page in sorted({1, max(1, pages // 3), max(1, 2 * pages // 3)}):
            prefix = target.with_name(f"_tmp_{letter}_{page}")
            subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-scale-to-y", "300",
                            "-scale-to-x", "-1", "-jpeg", str(path), str(prefix)], capture_output=True)
            for tmp in target.parent.glob(prefix.name + "*"):
                images.append(Image.open(tmp).convert("RGB"))
                images[-1].load()
                tmp.unlink()
        row = Image.new("RGB", (sum(i.width + 10 for i in images) + 40, 310), "white")
        ImageDraw.Draw(row).text((4, 150), letter, fill="red")
        x = 30
        for image in images:
            row.paste(image, (x, 5))
            x += image.width + 10
        rows.append(row)
    if rows:
        sheet = Image.new("RGB", (max(r.width for r in rows), 310 * len(rows)), "white")
        for number, row in enumerate(rows):
            sheet.paste(row, (0, 310 * number))
        sheet.save(target, quality=70)


def main():
    parser = argparse.ArgumentParser(description="Keep one brochure per model generation.")
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent / "brochures")
    parser.add_argument("--move", action="store_true", help="actually move the files")
    parser.add_argument("--rename", action="store_true", help='rename kept files like "1985 BMW 3 Series E30 US.pdf"')
    parser.add_argument("--flat", action="store_true", help="keep files in one folder, not model folders")
    parser.add_argument("--sheets", action="store_true", help="make preview pictures of each group")
    args = parser.parse_args()
    main_dir, extras = args.folder, args.folder / "Extras"
    pinned_file = main_dir / "pinned.txt"
    pinned = set()
    if pinned_file.exists():
        pinned = {line.strip() for line in pinned_file.read_text().splitlines()
                  if line.strip() and not line.startswith("#")}

    if not (shutil.which("pdfinfo") and shutil.which("pdftotext")):
        try:
            import pypdf  # noqa: F401
        except ImportError:
            print("Note: no PDF reader found, so files are judged by size alone and languages are not\n"
                  "checked. For better results: pip3 install pypdf\n")

    files = [p for p in sorted(main_dir.rglob("*.pdf"))
             if p.relative_to(main_dir).parts[0] not in ("Extras", "_previews")]
    files += sorted(extras.rglob("*.pdf"))
    print(f"Reading {len(files)} files ...", flush=True)
    info = {path: look_at(path) for path in files}

    def group_for(path):
        name = path.stem
        year = re.search(r"(?<!\d)(19[5-9]\d|20[0-4]\d)(?!\d)", name)
        inside = info[path]["year"]
        if year and inside and inside - int(year.group()) >= 2 and group_of(name):
            fixed = group_of(name.replace(year.group(), str(inside), 1))
            if fixed and fixed != group_of(name):
                print(f"Note: {path.name} is really a {inside} brochure, filing it as {fixed}")
                return fixed
        return group_of(name)

    groups = {}
    for path in files:
        groups.setdefault(group_for(path), []).append(path)

    # One file filed under two cars (the same brochure saved twice under different names)?
    # Give it to the car named most often in its text and set the other copy aside.
    by_print = {}
    for group, members in groups.items():
        for path in members:
            if group:
                by_print.setdefault(fingerprint(path), []).append((group, path))
    twin_spares = {}
    for entries in by_print.values():
        if len({g for g, _ in entries}) > 1:
            def mentions(group):
                model = re.escape(group.rsplit(" ", 1)[0])
                return len(re.findall(rf"(?<![a-z0-9]){model}(?![a-z0-9])", info[entries[0][1]]["text"], re.I))
            counts = {g: mentions(g) for g, _ in entries}
            owner = max(counts, key=counts.get)
            if sorted(counts.values())[-1] > sorted(counts.values())[-2]:
                for g, path in entries:
                    if g != owner:
                        groups[g].remove(path)
                        twin_spares[path] = extras / folder_name(g)

    keep = {}                                        # file -> where it belongs
    names = {}                                       # file -> its group, for --rename
    set_aside = duplicates = 0
    for group, members in sorted(groups.items(), key=lambda item: str(item[0])):
        if group is None:                            # not one car: leave alone
            for path in members:
                if path.parent == extras:
                    keep[path] = extras / folder_name(None)
            continue
        if not members:                              # everything here belonged to another car
            continue
        english = [p for p in members if not info[p]["foreign"]] or members
        set_aside += len(members) - len(english)
        unique = {}
        for path in sorted(english, key=lambda p: (extras in p.parents, p.name)):
            unique.setdefault(fingerprint(path), path)
        duplicates += len(english) - len(unique)
        candidates = list(unique.values())

        def score(p):
            return (p.name in pinned, info[p]["pages"], p.stat().st_size)

        pool = candidates
        top = max(candidates, key=score)
        searchable = [p for p in candidates if info[p]["has_text"]]
        if searchable and not info[top]["has_text"]:
            text_best = max(searchable, key=score)
            if info[text_best]["pages"] * 3 >= info[top]["pages"]:
                pool = searchable                    # skip the image-only scan
        pins = [p for p in candidates if p.name in pinned]
        best = max(pins or pool, key=score)
        print(f"{group}: keep {best.name} ({info[best]['pages']} pages, of {len(members)})")
        for path in members:
            home = main_dir if args.flat else main_dir / family(group)
            keep[path] = home if path == best or path.name in pinned else extras / folder_name(group)
            names[path] = group

        if args.sheets:
            previews = main_dir / "_previews"
            previews.mkdir(exist_ok=True)
            top_four = sorted(candidates, key=score, reverse=True)[:4]
            if len(top_four) > 1 and shutil.which("pdftoppm"):
                try:
                    contact_sheet(top_four, info, previews / (folder_name(group).replace(" ", "_") + ".jpg"))
                except ImportError:
                    print("  (preview pictures need Pillow: pip3 install pillow)")
                    args.sheets = False

    keep.update(twin_spares)
    def new_name(path, where):
        group = names.get(path)
        year = re.search(r"(?<!\d)(19[5-9]\d|20[0-4]\d)(?!\d)", path.stem)
        if not (args.rename and group and year and where.parts[:len(main_dir.parts)] == main_dir.parts
                and extras not in (where, *where.parents)):
            return path.name
        region = region_of(re.sub(r"[_-]+", " ", path.stem))
        return " ".join(filter(None, [year.group(), "BMW", group, region])) + ".pdf"

    moves = []
    renamed = {}
    for path, where in keep.items():
        target = where / new_name(path, where)
        if target != path:
            moves.append((path, target))
            renamed[path.name] = target.name
    if args.move:
        for source, target in moves:
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.move(str(source), str(target))
        if args.rename and pinned_file.exists():
            text = pinned_file.read_text()
            for old, new in renamed.items():
                text = text.replace(old, new)
            pinned_file.write_text(text)

    if moves:
        print("\nMoves:" if args.move else "\nWould move:")
        for source, target in moves[:40]:
            print(f"  {source.name}  ->  {'' if target.parent == main_dir else target.parent.name + '/'}")
        if len(moves) > 40:
            print(f"  ... and {len(moves) - 40} more")
    print(f"\n{len([g for g, m in groups.items() if g and m])} groups. {duplicates} duplicates and {set_aside} files in "
          f"another language set aside.\n{len(moves)} files {'moved' if args.move else 'would move'}.")


if __name__ == "__main__":
    main()

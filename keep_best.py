#!/usr/bin/env python3
"""Keep one brochure for each BMW model and generation.

  python3 keep_best.py           preview only, nothing moves
  python3 keep_best.py --move    move spares to brochures/Extras

"Best" means most pages, then largest file. Nothing is ever deleted.
To force a file to stay, put its file name on a line in brochures/pinned.txt.
"""
import argparse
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
SPECIAL = [
    (r"accessor|model range|full ?line|x ?line|lineup", None),   # not one car: leave alone
    (r"isetta", "Isetta"),
    (r"new ?six.*coupe", "3.0 CS coupe"),
    (r"new ?six|bavaria", "New Six sedan"),
    (r"\b(1502|1602|1802)\b|\b2002 ?(tii|ti|turbo)\b|us 2002 |us 02 ", "02 Series"),
    (r"alpina", None),
    (r"[34] ?series ?gt", "3/4 Series GT"),
    (r"5 ?series ?g(t|ran ?tur)", "5 Series GT"),
    (r"gran ?coupe", None),
]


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


def pages(path):
    """Page count, using poppler or pypdf if installed; 0 if neither is."""
    if shutil.which("pdfinfo"):
        out = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, errors="replace").stdout
        match = re.search(r"^Pages:\s+(\d+)", out, re.M)
        return int(match.group(1)) if match else 0
    try:
        from pypdf import PdfReader
        return len(PdfReader(path).pages)
    except Exception:
        return 0


def main():
    parser = argparse.ArgumentParser(description="Keep one brochure per model generation.")
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent / "brochures")
    parser.add_argument("--move", action="store_true", help="actually move the files")
    args = parser.parse_args()
    main_dir, extras = args.folder, args.folder / "Extras"
    pinned_file = main_dir / "pinned.txt"
    pinned = set(pinned_file.read_text().split("\n")) if pinned_file.exists() else set()

    try:
        import pypdf  # noqa: F401
    except ImportError:
        if not shutil.which("pdfinfo"):
            print("Note: no page counter found, so comparing file sizes. For page counts: pip3 install pypdf\n")

    groups = {}
    for path in sorted(main_dir.glob("*.pdf")) + sorted(extras.glob("*.pdf")):
        group = group_of(path.stem)
        if group:
            groups.setdefault(group, []).append(path)

    moves = []
    for group, files in sorted(groups.items()):
        best = max(files, key=lambda f: (f.name in pinned, pages(f), f.stat().st_size))
        print(f"{group}: keep {best.name} (of {len(files)})")
        for f in files:
            wanted = main_dir if f == best or f.name in pinned else extras
            if f.parent != wanted:
                moves.append((f, wanted / f.name))

    if args.move:
        extras.mkdir(parents=True, exist_ok=True)
        for source, target in moves:
            if not target.exists():
                shutil.move(str(source), str(target))
    print(f"\n{len(groups)} groups, {len(moves)} files {'moved' if args.move else 'would move'}")


if __name__ == "__main__":
    main()

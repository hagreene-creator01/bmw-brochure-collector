# BMW brochure collector

Finds BMW sales brochures (PDF) on public websites, downloads them, then keeps one for each model and generation.

This repository holds **only code**. No brochures are included. Brochures belong to BMW and the people who scanned them, so download for personal use, check each site's terms, and don't re-upload them.

## You need

- Python 3.9 or newer
- `curl` (already on macOS)
- Optional, for page counts and language checks: `pip3 install pypdf`

## Setup by operating system

First download the code: **Code → Download ZIP** on the repository page, then unzip it. Run the commands from inside the unzipped folder.

**macOS**

1. Install Python 3.9 or newer from python.org.
2. Open Terminal, type `cd ` (with a space), drag the folder into the window and press Return.
3. Use the commands below as written (`python3`).

**Windows 10 or 11**

1. Install Python from python.org.
2. In the folder, right-click an empty space and choose Open in Terminal. On Windows 10, type `cmd` in the address bar instead.
3. Optional: `py -m pip install pypdf`
4. Use the commands below, but write `py` instead of `python3`.

**Linux (Ubuntu or Debian)**

1. Run `sudo apt update` then `sudo apt install python3 curl python3-pypdf`
2. Open a terminal in the folder and use the commands below as written.

Not yet tested on Windows or Linux.

## Use it

```bash
python3 get_brochures.py --list    # see what it would download
python3 get_brochures.py           # download into ./brochures
python3 keep_best.py               # preview the sort
python3 keep_best.py --move        # keep one per car in a folder per model, spares into brochures/Extras
python3 keep_best.py --move --rename   # same, and rename kept files like 1985 BMW 3 Series E30 US.pdf
python3 keep_best.py --sheets      # optional: pictures of each group's candidates to judge by eye
```

A full run can be hundreds of files and several gigabytes. Stop with Control+C and run it again to carry on.

## Add a model to the search

Open `get_brochures.py` and add the name or chassis code to `MODELS`:

```python
MODELS = ["e9", "e21", ..., "z3", "f87", "x7"]
```

This widens the **archive.org** search. The other websites are read page by page, so their files are picked up whatever the model.

To have a new model sorted too, add it to `GENERATIONS` in `keep_best.py` with the first model year of each generation:

```python
"X7": [(2019, "G07")],
```

`keep_best.py` reads file names such as `BMW_US X7_2020.pdf`. A brand new naming style (not `X`, `M`, `Z`, `i` or `Series`) also needs a line in `SPECIAL`:

```python
(r"\bix\b", "iX"),
```

## Add a website

Add an entry to `SITES` in `get_brochures.py`:

```python
{"start": "https://example.com/bmw-brochures", "follow": None, "english": True},
```

| Setting | Meaning |
|---|---|
| `start` | The page that links to the PDFs |
| `follow` | A regular expression for other pages to read, such as `r"https://example\.com/bmw/\d{4}$"`, or `None` |
| `english` | `True` takes only files named as English (US, UK, AUS, INT). `False` takes all but those marked as another language |

Then run `--list` to check what it finds. A site works if its page has ordinary links ending in `.pdf`, on the same domain, with `bmw` in the file name. Sites that build links with JavaScript or need a login won't work.

For a single file, add it to `DIRECT`:

```python
"BMW E31 1993.pdf": "https://example.com/e31.pdf",
```

## How "best" is chosen

`keep_best.py` puts every brochure into a group, one per model and generation (a 3 Series E90, an X5 E70, an M3 E46 and so on), then keeps one from each group:

1. Brochures in another language (German, Dutch, French, Spanish) are set aside.
2. Exact duplicates count once. A file saved under two cars goes to the car named most often in its text, and a file whose name says 2005 but whose text is all about 2008 is filed as 2008.
3. Most pages wins, then the largest file. An image-only scan is passed over if there is a searchable file at least a third as long.
4. A file named in `brochures/pinned.txt` (one file name per line) always stays.

Saloons, coupés, convertibles and wagons of one generation compete together. Every M car has its own group, and so do the i cars, the 2002, the M6 Gran Coupé, the 4 Series Gran Coupé, the 3 Series GT and the 5 Series GT. Whole-range and accessory brochures are left alone.

The kept brochures go into one folder per model (`3 Series`, `M3`, `X5`, `Range and other` and so on, every generation together). Use `--flat` to keep them all in one folder instead. With `--rename` they are named `1985 BMW 3 Series E30 US.pdf` (year, model, generation, region), so each folder lists oldest first.

The spares are sorted into `brochures/Extras/<model and generation>/`, for example `Extras/3 Series E30/`. Nothing is deleted, and you can move any file back by hand. Add it to `pinned.txt` so a later run keeps it there.

The script cannot see how a brochure looks. Run `python3 keep_best.py --sheets` (needs `pdftoppm` or poppler, and `pip3 install pillow`) to get a picture of the cover and two inside pages of each candidate in `brochures/_previews/`, then pin your favourite. The download script skips anything already in `brochures`, including every folder inside it.

## Limits

Websites change, so some sources may stop working or find nothing. Language is guessed from file names and listing details. This project is not affiliated with BMW.

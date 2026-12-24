"""Files to rows of text, using only the standard library. CSV, Excel (.xlsx), JSON and Tally's own XML export are supported; old .xls and PDFs are not."""
import base64
import csv
import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
MAX_ROWS = 20000
MAX_COLS = 500
MAX_CELLS = 2_000_000
MAX_SHEETS = 50


MAX_UNZIPPED = 100_000_000  # a real register is a few MB unpacked; a tiny upload must not unpack to gigabytes in memory


class Unreadable(Exception):
    pass


def open_zip(data: bytes) -> zipfile.ZipFile:
    """An .xlsx or .docx is a zip. Checking the sizes its headers give bounds memory only if parts are read with part()."""
    z = zipfile.ZipFile(io.BytesIO(data))
    if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
        raise Unreadable("This file is too big inside. Save only the sheet you need and try again")
    if any(i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for i in z.infolist()):  # bzip2 and lzma unpack without limit
        raise Unreadable("This file is packed in an unusual way. Save it again and try again")
    return z


def part(z: zipfile.ZipFile, name: str) -> bytes:
    """One file of the zip. A read with a length unpacks no more than that; z.read() unpacks everything, whatever the header says."""
    with z.open(name) as f:
        return f.read(z.getinfo(name).file_size + 1)


def _col(ref: str) -> int:
    letters = re.match(r"[A-Z]{1,3}(?![A-Z])", ref or "")
    n = 0
    for ch in letters.group() if letters else "ZZZ":  # no usable reference counts as too far right
        n = n * 26 + ord(ch) - 64
    if n > MAX_COLS:
        raise Unreadable("Too many columns. Save only the columns you need and try again")
    return n - 1


REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def sheets(data: bytes) -> dict[str, list[list]]:
    """Every sheet of a workbook, by the name on its tab."""
    try:
        z = open_zip(data)
        target = {r.get("Id"): r.get("Target") for r in ET.fromstring(part(z, "xl/_rels/workbook.xml.rels"))}
        paths = {s.get("name"): "xl/" + target[s.get(REL)].removeprefix("/xl/").removeprefix("xl/") for s in ET.fromstring(part(z, "xl/workbook.xml")).iter("{%s}sheet" % NS["m"])}
        if len(paths) > MAX_SHEETS or len(set(paths.values())) < len(paths):
            raise Unreadable("This workbook has too many sheets. Save only the sheets you need and try again")
        return {name: _xlsx(data, path) for name, path in paths.items()}
    except (zipfile.BadZipFile, KeyError, ET.ParseError):
        raise Unreadable("This is not a readable .xlsx file")


def _xlsx(data: bytes, path: str | None = None) -> list[list]:
    """The first sheet, or the one at `path` inside the workbook."""
    try:
        z = open_zip(data)
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(part(z, "xl/sharedStrings.xml")).findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
        sheet = ET.fromstring(part(z, path or sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]))
    except (zipfile.BadZipFile, KeyError, IndexError, ET.ParseError):
        raise Unreadable("This is not a readable .xlsx file")
    rows, total = [], 0
    for r in sheet.iter("{%s}row" % NS["m"]):
        cells = {}
        for c in r.findall("m:c", NS):
            v = c.find("m:v", NS)
            if c.get("t") == "inlineStr":
                val = "".join(t.text or "" for t in c.iter("{%s}t" % NS["m"]))
            elif v is None or v.text is None:
                continue
            else:
                val = shared[int(v.text)] if c.get("t") == "s" else v.text
            cells[_col(c.get("r"))] = val
        rows.append([cells.get(i, "") for i in range(max(cells) + 1)] if cells else [])
        total += len(rows[-1])
        if len(rows) > MAX_ROWS or total > MAX_CELLS:
            raise Unreadable("Too many rows")
    return rows


def _check_size(rows: int, cols: int) -> None:
    if rows > MAX_ROWS:
        raise Unreadable("Too many rows")
    if cols > MAX_COLS or rows * cols > MAX_CELLS:
        raise Unreadable("Too many columns. Save only the columns you need and try again")


def read(name: str, text: str | None, b64: str | None) -> tuple[str, list[str], list[dict]]:
    """Returns (kind, headers, rows) with every value kept as the text found in the file."""
    low = name.lower()
    try:
        if low.endswith(".xlsx"):
            grid = _xlsx(base64.b64decode(b64 or "", validate=True))
            kind = "xlsx"
        elif low.endswith(".json"):
            data = json.loads(text or "")
            if isinstance(data, dict):
                data = next((v for v in data.values() if isinstance(v, list)), None)
            if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
                raise Unreadable("The JSON must be a list of records")
            heads = list(dict.fromkeys(k for r in data for k in r))
            _check_size(len(data), len(heads))
            grid = [heads] + [[("" if r.get(h) is None else str(r.get(h))) for h in heads] for r in data]
            kind = "json"
        elif low.endswith((".csv", ".txt")):
            grid = list(csv.reader(io.StringIO(text or "")))
            kind = "csv"
        elif low.endswith(".xml"):
            from .tally import rows as tally_rows  # tally.py needs Unreadable from here
            return ("tally", *tally_rows(base64.b64decode(b64, validate=True) if b64 else (text or "").encode()))
        else:
            raise Unreadable("Use a .csv, .xlsx, .xml (Tally) or .json file. Save an old .xls file as .xlsx first")
    except (ValueError, json.JSONDecodeError):
        raise Unreadable("The file could not be read")
    grid = [r for r in grid if any(str(c).strip() for c in r)]
    if len(grid) < 2:
        raise Unreadable("The file needs a header row and at least one row")
    start = next((i for i, r in enumerate(grid[:15]) if sum(1 for c in r if str(c).strip()) >= 3), 0)  # Tally exports put a title above the header
    heads = [str(h).strip()[:200] for h in grid[start]]  # column names are matched with patterns, so keep them short
    _check_size(len(grid) - start - 1, len(heads))
    if len({h.lower() for h in heads if h}) < len([h for h in heads if h]):
        raise Unreadable("Two columns have the same header")
    total = lambda r: re.fullmatch(r"(grand\s*)?total:?", next((str(c).strip().lower() for c in r if str(c).strip()), ""))  # noqa: E731  the sum line at the foot is not a bill
    rows = [{h: (str(r[i]).strip() if i < len(r) else "") for i, h in enumerate(heads) if h} for r in grid[start + 1:] if not total(r)]
    return kind, [h for h in heads if h], rows

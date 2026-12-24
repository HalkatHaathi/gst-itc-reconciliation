"""A one-page PDF with the standard library: Helvetica text only, A4. Enough for a printed summary; no images or fonts to embed."""
WIDE = {",": 278, ".": 278, " ": 278, "-": 333}  # Helvetica widths per 1000; every digit is 556


def _width(text: str, size: float) -> float:
    return sum(WIDE.get(c, 556) for c in text) * size / 1000  # shortcut: exact only for numbers, used to right-align them


def _esc(text: str) -> str:
    return text.encode("latin-1", "replace").decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def page(lines: list[tuple]) -> bytes:
    """lines: (size, bold, [(x, text) or (x, text, "right")]) from the top down; each line moves down by 1.5 times its size."""
    y, ops = 800.0, []
    for size, bold, cells in lines:
        y -= size * 1.5
        for x, text, *align in cells:
            if text:
                at = x - _width(text, size) if align else x
                ops.append(f"BT /F{2 if bold else 1} {size} Tf {at:.1f} {y:.1f} Td ({_esc(text)}) Tj ET")
    stream = "\n".join(ops).encode("latin-1")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"]
    out, at = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        at.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)

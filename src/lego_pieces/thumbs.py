"""Small pictures of each build for the website's build picker.

Student Scissors posts have no photos, so the picture is the last page of the
instructions PDF (the finished model), with the step number and parts box
blanked and the margins trimmed. BrickMecha pages name a YouTube video, whose
thumbnail the page loads directly.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageChops, ImageDraw

SIZE = (240, 180)
PARTS_BOX = (215, 238, 254)  # background of the "parts for this step" box
# Posts whose instructions PDF is attached to another post.
PDF_FROM = {"97342773": "92244780"}  # Ironhide [UPDATE] -> Ironhide


def _ink(im: Image.Image) -> Image.Image:
    """Mask of everything that isn't white page."""
    return ImageChops.difference(im, Image.new("RGB", im.size, "white")).convert("L").point(lambda v: 255 if v > 12 else 0)


def _blank_step_header(im: Image.Image) -> None:
    """White out the step number and parts box in the top-left corner."""
    w, h = im.size
    draw = ImageDraw.Draw(im)
    corner = im.crop((0, 0, w * 2 // 3, h // 3))
    near = Image.eval(ImageChops.difference(corner, Image.new("RGB", corner.size, PARTS_BOX)).convert("L"),
                      lambda v: 255 if v < 8 else 0)
    box = near.getbbox()
    if box and sum(near.histogram()[255:]) > 150:
        draw.rectangle((0, 0, box[2] + 4, box[3] + 4), fill="white")
    # The step number alone: blank the corner when nothing crosses its edges (so it isn't part of the model).
    ink = _ink(im)
    for frac in (0.20, 0.16, 0.12, 0.08):
        x, y = int(w * frac), int(h * 0.19)
        if not ink.crop((x, 0, x + 2, y)).getbbox() and not ink.crop((0, y, x + 2, y + 2)).getbbox():
            draw.rectangle((0, 0, x, y), fill="white")
            break


def render_model(pdf_path: Path) -> bytes:
    """WebP thumbnail of the finished model, from the last pages of an instructions PDF.

    The last step usually shows the whole model, but some PDFs end on an accessory or
    a zoomed-in detail that runs off the page. Use the last page unless it's zoomed in;
    then the nearest earlier page (of the last five) that isn't.
    """
    pdf = pdfium.PdfDocument(pdf_path)
    best = None
    for index in range(len(pdf) - 1, max(-1, len(pdf) - 6), -1):
        im = pdf[index].render(scale=0.8).to_pil().convert("RGB")
        _blank_step_header(im)
        ink = _ink(im)
        box = ink.getbbox()
        if not box:
            continue
        whole = box[0] > 2 and box[1] > 2 and box[2] < im.width - 2 and box[3] < im.height - 2
        if best is None or whole:
            best = (whole, im, box)
        if whole:
            break
    if best is None:
        raise ValueError(f"{pdf_path}: last pages are blank")
    _, im, box = best
    im = im.crop((max(0, box[0] - 6), max(0, box[1] - 6), min(im.width, box[2] + 6), min(im.height, box[3] + 6)))
    im.thumbnail(SIZE, Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "WEBP", quality=60, method=6)
    return out.getvalue()


def student_scissors_thumbs(raw_dir: Path, build_ids: set[str]) -> dict[str, bytes]:
    """build id -> WebP bytes, from each post's longest instructions PDF."""
    thumbs = {}
    for post_dir in sorted(p for p in raw_dir.iterdir() if p.is_dir()):
        post_id = post_dir.name.split()[0]
        if post_id not in build_ids:
            continue
        source = next(raw_dir.glob(f"{PDF_FROM[post_id]} *"), post_dir) if post_id in PDF_FROM else post_dir
        pdfs = sorted(source.glob("*.pdf"), key=lambda p: -len(pdfium.PdfDocument(p)))
        if pdfs:
            thumbs[post_id] = render_model(pdfs[0])
    return thumbs


def youtube_id(page: str) -> str | None:
    match = re.search(r'property="og:image" content="https://img\.youtube\.com/vi/([\w-]{6,20})/', page)
    return match.group(1) if match else None

"""Text of a payment receipt, read on our own server: Tesseract for pictures,
poppler for PDF. Nothing is sent anywhere, and nothing is paid for.

The files come from strangers, so the tools run as separate processes with a
time limit, one at a time.
"""

import asyncio
import logging
import os
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

logger = logging.getLogger(__name__)

MAX_BYTES = 10 * 1024 * 1024
_TIMEOUT = 40  # seconds for one tool
_MAX_TEXT = 20_000
_MAX_PIXELS = 40_000_000  # a phone photo is 12 to 25 million
_LONG_SIDE = 2600
_one_at_a_time = asyncio.Semaphore(1)


async def _run(*command: str) -> str:
    """Output of the tool, empty if it failed or took too long."""
    process = await asyncio.create_subprocess_exec(
        *command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(), _TIMEOUT)
    except TimeoutError:
        logger.warning("%s took too long", command[0])
        return ""
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    return output.decode("utf-8", "replace") if process.returncode == 0 else ""


def _prepare(source: Path) -> list[Path]:
    """The picture in grey, and once more with only what differs from the
    background: pale grey print (the date on a Ziina page) and light text on
    dark become black on white.
    """
    with Image.open(source) as image:
        if image.width * image.height > _MAX_PIXELS:
            return []
        image.draft("L", (_LONG_SIDE, _LONG_SIDE))  # JPEG: decode it smaller at once
        grey = ImageOps.exif_transpose(image).convert("L")
    scale = min(2.0, _LONG_SIDE / max(grey.size))
    grey = grey.resize((max(1, round(grey.width * scale)), max(1, round(grey.height * scale))))
    difference = ImageChops.difference(grey, grey.filter(ImageFilter.BoxBlur(40)))
    contrast = ImageOps.invert(ImageOps.autocontrast(difference, cutoff=1))
    pictures = []
    for name, picture in (("grey", grey), ("contrast", contrast)):
        pictures.append(source.with_name(f"{name}.png"))
        picture.save(pictures[-1])
    return pictures


async def _ocr(source: Path) -> str:
    try:
        pictures = await asyncio.to_thread(_prepare, source)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        logger.info("Not a readable picture: %s", exc)
        return ""
    # 6: one block of text, keeps a label and its value on the same line.
    texts = [
        await _run("tesseract", str(p), "stdout", "-l", "eng+rus", "--psm", "6") for p in pictures
    ]
    return "\n".join(texts)


async def read_text(data: bytes) -> str:
    """Everything that can be read on the receipt; empty if nothing."""
    async with _one_at_a_time:
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "receipt"
            source.write_bytes(data)
            if not data.startswith(b"%PDF"):
                return (await _ocr(source))[:_MAX_TEXT]
            text = await _run("pdftotext", "-layout", "-l", "2", str(source), "-")
            if text.strip():
                return text[:_MAX_TEXT]
            page = Path(folder) / "page"  # a scan: no text inside, only a picture
            await _run(
                "pdftoppm", "-png", "-singlefile", "-scale-to", "2000", str(source), str(page)
            )
            picture = page.with_suffix(".png")
            return (await _ocr(picture))[:_MAX_TEXT] if picture.exists() else ""

from pathlib import Path
from typing import Any

import pdfplumber
from models import BoundingBox, ParsedDocument, ParsedPage, Picture, Table, TextBlock
from pypdf import PdfReader
from utils.logger import get_logger

logger = get_logger(__name__)


def parse_document(path: str | Path) -> ParsedDocument:
    """
    Parse a PDF document at *path* and return a :class:`ParsedDocument`.

    Parameters
    ----------
    path:
        Absolute or relative path to a .pdf file.

    Returns
    -------
    ParsedDocument
        Structured extraction result containing text, tables and pictures
        together with their bounding-box coordinates for every page.
    """
    path = Path(path).resolve()
    logger.info("Starting document parsing: %s", path)

    if not path.exists():
        logger.error("File not found: %s", path)
        raise FileNotFoundError(f"Document not found: {path}")

    if path.suffix.lower() != ".pdf":
        logger.warning("File extension is not .pdf — attempting to parse anyway.")

    # ------------------------------------------------------------------
    # Open with both libraries:
    #   • pdfplumber  → text blocks + tables + their coordinates
    #   • pypdf       → image (picture) extraction
    # ------------------------------------------------------------------
    logger.info("Opening document with pdfplumber …")
    plumber_pdf = pdfplumber.open(str(path))

    logger.info("Opening document with pypdf …")
    pypdf_reader = PdfReader(str(path))

    total_pages = len(plumber_pdf.pages)
    logger.info("Total pages detected: %d", total_pages)

    document = ParsedDocument(path=str(path), total_pages=total_pages)

    for page_idx in range(total_pages):
        page_number = page_idx + 1
        logger.info("── Processing page %d / %d ──", page_number, total_pages)

        plumber_page = plumber_pdf.pages[page_idx]
        pypdf_page = pypdf_reader.pages[page_idx]

        parsed_page = ParsedPage(page_number=page_number)

        # --------------------------------------------------------------
        # 1. TEXT EXTRACTION
        # --------------------------------------------------------------
        parsed_page = _extract_text(plumber_page, parsed_page)

        # --------------------------------------------------------------
        # 2. TABLE EXTRACTION
        # --------------------------------------------------------------
        parsed_page = _extract_tables(plumber_page, parsed_page)

        # --------------------------------------------------------------
        # 3. PICTURE / IMAGE EXTRACTION
        # --------------------------------------------------------------
        parsed_page = _extract_pictures(plumber_page, pypdf_page, parsed_page)

        document.pages.append(parsed_page)
        logger.info(
            "Page %d done — text_blocks=%d, tables=%d, pictures=%d",
            page_number,
            len(parsed_page.text_blocks),
            len(parsed_page.tables),
            len(parsed_page.pictures),
        )

    plumber_pdf.close()
    logger.info("Parsing complete. Pages processed: %d", total_pages)
    return document


def _extract_text(plumber_page: Any, parsed_page: ParsedPage) -> ParsedPage:
    """Extract word-level text blocks with bounding boxes."""
    logger.debug("  [text] Extracting words from page %d …", parsed_page.page_number)

    words = plumber_page.extract_words(
        x_tolerance=3,
        y_tolerance=3,
        keep_blank_chars=False,
        use_text_flow=True,
    )

    if not words:
        logger.debug("  [text] No words found on page %d.", parsed_page.page_number)
        parsed_page.full_text = ""
        return parsed_page

    for word in words:
        bbox = BoundingBox(
            x0=word["x0"],
            y0=word["top"],  # pdfplumber uses 'top' (distance from top edge)
            x1=word["x1"],
            y1=word["bottom"],
        )
        parsed_page.text_blocks.append(TextBlock(text=word["text"], bbox=bbox))

    # Full plain text (preserving layout)
    parsed_page.full_text = plumber_page.extract_text() or ""
    logger.debug(
        "  [text] Extracted %d word blocks (%d chars total).",
        len(parsed_page.text_blocks),
        len(parsed_page.full_text),
    )
    return parsed_page


def _extract_tables(plumber_page: Any, parsed_page: ParsedPage) -> ParsedPage:
    """Extract tables together with their bounding boxes."""
    logger.debug("  [tables] Extracting tables from page %d …", parsed_page.page_number)

    # find_tables() returns Table objects with .bbox and .extract()
    plumber_tables = plumber_page.find_tables()

    if not plumber_tables:
        logger.debug("  [tables] No tables found on page %d.", parsed_page.page_number)
        return parsed_page

    for t_idx, plumber_table in enumerate(plumber_tables):
        raw_bbox = plumber_table.bbox  # (x0, top, x1, bottom)
        bbox = BoundingBox(
            x0=raw_bbox[0],
            y0=raw_bbox[1],
            x1=raw_bbox[2],
            y1=raw_bbox[3],
        )
        rows = plumber_table.extract()  # list[list[str | None]]
        parsed_page.tables.append(Table(rows=rows, bbox=bbox))
        logger.debug(
            "  [tables] Table %d: %d rows, bbox=%s",
            t_idx + 1,
            len(rows),
            bbox.as_dict(),
        )

    logger.debug(
        "  [tables] Total tables on page %d: %d",
        parsed_page.page_number,
        len(parsed_page.tables),
    )
    return parsed_page


def _extract_pictures(
    plumber_page: Any,
    pypdf_page: Any,
    parsed_page: ParsedPage,
) -> ParsedPage:
    """
    Extract images and their bounding boxes.

    pdfplumber exposes image metadata (coordinates, width, height).
    pypdf is used to pull the actual image bytes.
    """
    logger.debug(
        "  [pictures] Extracting images from page %d …", parsed_page.page_number
    )

    # pdfplumber stores image metadata under .images
    plumber_images = plumber_page.images
    if not plumber_images:
        logger.debug(
            "  [pictures] No images found on page %d.", parsed_page.page_number
        )
        return parsed_page

    # Build image-bytes list from pypdf (order matches pdfplumber order)
    pypdf_images: list[Any] = []
    try:
        pypdf_images = list(pypdf_page.images)
    except Exception as exc:
        logger.warning("  [pictures] Could not extract image bytes via pypdf: %s", exc)

    for img_idx, img_meta in enumerate(plumber_images):
        bbox = BoundingBox(
            x0=img_meta.get("x0", 0.0),
            y0=img_meta.get("top", 0.0),  # pdfplumber convention
            x1=img_meta.get("x1", 0.0),
            y1=img_meta.get("bottom", 0.0),
        )

        # Attempt to retrieve raw bytes from pypdf
        img_bytes: bytes | None = None
        if img_idx < len(pypdf_images):
            try:
                img_bytes = pypdf_images[img_idx].data
            except Exception as exc:
                logger.debug(
                    "  [pictures] Could not read bytes for image %d: %s", img_idx, exc
                )

        picture = Picture(
            index=img_idx,
            width=img_meta.get("width", 0.0),
            height=img_meta.get("height", 0.0),
            bbox=bbox,
            image_bytes=img_bytes,
        )
        parsed_page.pictures.append(picture)
        logger.debug(
            "  [pictures] Image %d: size=(%s x %s), bbox=%s, bytes=%s",
            img_idx,
            picture.width,
            picture.height,
            bbox.as_dict(),
            f"{len(img_bytes)} bytes" if img_bytes else "unavailable",
        )

    logger.debug(
        "  [pictures] Total images on page %d: %d",
        parsed_page.page_number,
        len(parsed_page.pictures),
    )
    return parsed_page

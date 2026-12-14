from __future__ import annotations

import base64
from pathlib import Path
from typing import Sequence

from PIL import Image


def export_clickable_pdf(
    png_paths: Sequence[str],
    output_pdf_path: str,
    cta_url: str,
    cta_bbox_px: tuple[int, int, int, int],
    slide_width_px: int = 1080,
    slide_height_px: int = 1350,
) -> str:
    """
    Combines rendered PNG slides into a multi-page PDF and embeds a real clickable
    hyperlink annotation over `cta_bbox_px` on the final slide.
    Requires: pip install pymupdf
    """
    import fitz  # PyMuPDF

    if not png_paths:
        raise ValueError("No PNG slides provided for PDF export.")

    doc = fitz.open()
    for idx, img_path in enumerate(png_paths):
        page = doc.new_page(width=slide_width_px, height=slide_height_px)
        page.insert_image(fitz.Rect(0, 0, slide_width_px, slide_height_px), filename=img_path)

        # Attach clickable URI link on the final slide
        if idx == len(png_paths) - 1 and cta_url.strip():
            x0, y0, x1, y1 = cta_bbox_px
            link_rect = fitz.Rect(x0, y0, x1, y1)
            page.insert_link(
                {
                    "kind": fitz.LINK_URI,
                    "from": link_rect,
                    "uri": cta_url.strip(),
                }
            )

    out_path = Path(output_pdf_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    doc.close()
    return str(out_path)


def export_clickable_mp4_html_wrapper(
    mp4_filename: str,
    output_html_path: str,
    cta_url: str,
    cta_label: str,
    cta_bbox_px: tuple[int, int, int, int],
    show_from_second: float = 0.0,
    slide_width_px: int = 1080,
    slide_height_px: int = 1350,
) -> str:
    """
    Generates a portable HTML5 player wrapper around an MP4 video that overlays
    an actual clickable <a> hotspot over the CTA coordinates when the final
    slide appears.
    """
    x0, y0, x1, y1 = cta_bbox_px
    left_pct = (x0 / slide_width_px) * 100
    top_pct = (y0 / slide_height_px) * 100
    width_pct = ((x1 - x0) / slide_width_px) * 100
    height_pct = ((y1 - y0) / slide_height_px) * 100

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Interactive Video Deck</title>
<style>
  body {{
    margin: 0;
    background: #0b0f19;
    display: flex;
    justify-content: center;
    align-items: center;
    min-height: 100vh;
    font-family: system-ui, -apple-system, sans-serif;
  }}
  .player-wrap {{
    position: relative;
    width: min(92vw, 460px);
    aspect-ratio: {slide_width_px} / {slide_height_px};
    border-radius: 14px;
    overflow: hidden;
    box-shadow: 0 20px 50px rgba(0,0,0,0.6);
  }}
  video {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }}
  .cta-hotspot {{
    position: absolute;
    left: {left_pct:.2f}%;
    top: {top_pct:.2f}%;
    width: {width_pct:.2f}%;
    height: {height_pct:.2f}%;
    display: none;
    align-items: center;
    justify-content: center;
    text-decoration: none;
    border-radius: 12px;
    cursor: pointer;
    background: rgba(255, 255, 255, 0.04);
    border: 2px solid rgba(255, 255, 255, 0.35);
    transition: transform 0.15s ease, background 0.15s ease;
  }}
  .cta-hotspot:hover {{
    background: rgba(255, 255, 255, 0.14);
    transform: scale(1.02);
  }}
  .sr-only {{
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0,0,0,0);
  }}
</style>
</head>
<body>
  <div class="player-wrap">
    <video id="deckVideo" src="{mp4_filename}" controls playsinline></video>
    <a id="ctaLink" class="cta-hotspot" href="{cta_url}" target="_blank" rel="noopener noreferrer">
      <span class="sr-only">{cta_label}</span>
    </a>
  </div>
  <script>
    const video = document.getElementById('deckVideo');
    const cta = document.getElementById('ctaLink');
    const triggerSec = {show_from_second};
    video.addEventListener('timeupdate', () => {{
      if (video.currentTime >= triggerSec) {{
        cta.style.display = 'flex';
      }} else {{
        cta.style.display = 'none';
      }}
    }});
  </script>
</body>
</html>
"""
    out_path = Path(output_html_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    return str(out_path)
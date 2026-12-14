from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any

from PIL import Image, PngImagePlugin

METADATA_KEY = "ApexmorphCTASpec"


@dataclass
class EmbeddedCTA:
    url: str
    label: str
    x0: int
    y0: int
    x1: int
    y1: int
    canvas_width: int = 1080
    canvas_height: int = 1350
    start_sec: float = 0.0
    end_sec: float = 9999.0

    def to_json(self) -> str:
        return json.dumps(asdict(self), separators=(",", ":"))

    @classmethod
    def from_json(cls, raw: str) -> "EmbeddedCTA | None":
        try:
            data: dict[str, Any] = json.loads(raw)
            return cls(
                url=str(data["url"]),
                label=str(data.get("label", "Open Link")),
                x0=int(data["x0"]),
                y0=int(data["y0"]),
                x1=int(data["x1"]),
                y1=int(data["y1"]),
                canvas_width=int(data.get("canvas_width", 1080)),
                canvas_height=int(data.get("canvas_height", 1350)),
                start_sec=float(data.get("start_sec", 0.0)),
                end_sec=float(data.get("end_sec", 9999.0)),
            )
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None


def embed_cta_in_png(
    input_png_path: str,
    output_png_path: str,
    cta: EmbeddedCTA,
) -> str:
    """
    Writes CTA hotspot coordinates, label, and URL into a PNG text chunk
    while preserving visual pixels.
    """
    src_path = Path(input_png_path)
    dst_path = Path(output_png_path)
    dst_path.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(src_path) as img:
        png_info = PngImagePlugin.PngInfo()
        # Preserve existing text metadata if present
        for k, v in (img.info or {}).items():
            if isinstance(k, str) and isinstance(v, str) and k != METADATA_KEY:
                png_info.add_text(k, v)
        png_info.add_text(METADATA_KEY, cta.to_json())
        img.save(dst_path, format="PNG", pnginfo=png_info)

    return str(dst_path)


def extract_cta_from_png(png_path: str) -> EmbeddedCTA | None:
    """
    Extracts embedded CTA hotspot metadata from a PNG file.
    """
    path = Path(png_path)
    if not path.exists():
        return None
    with Image.open(path) as img:
        raw = (img.info or {}).get(METADATA_KEY)
        if isinstance(raw, str):
            return EmbeddedCTA.from_json(raw)
    return None


def embed_cta_in_mp4(
    input_mp4_path: str,
    output_mp4_path: str,
    cta: EmbeddedCTA,
) -> str:
    """
    Embeds CTA hotspot JSON into MP4 container metadata via ffmpeg.
    Falls back to copying the file + writing a .cta.json sidecar if ffmpeg
    is not installed in the current environment.
    """
    src_path = Path(input_mp4_path)
    dst_path = Path(output_mp4_path)
    dst_path.parent.mkdir(parents=True, exist_ok=True)

    payload_str = cta.to_json()
    ffmpeg_bin = shutil.which("ffmpeg")

    if ffmpeg_bin:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(src_path),
            "-c",
            "copy",
            "-metadata",
            f"comment={payload_str}",
            "-metadata",
            f"description={cta.url}",
            str(dst_path),
        ]
        completed = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if completed.returncode == 0 and dst_path.exists():
            return str(dst_path)

    # Fallback if ffmpeg is unavailable or stream copy fails
    shutil.copy2(src_path, dst_path)
    sidecar = dst_path.with_suffix(".cta.json")
    sidecar.write_text(json.dumps(asdict(cta), indent=2), encoding="utf-8")
    return str(dst_path)
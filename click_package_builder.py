from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Literal, Sequence

ActionType = Literal["open_url", "show_card", "copy_keyword"]


@dataclass
class SlideClickRule:
    slide_number: int
    action_type: ActionType
    target_value: str
    response_title: str = ""
    response_message: str = ""
    start_sec: float = 0.0
    end_sec: float = 9999.0


def build_click_package(
    output_dir: str,
    png_paths: Sequence[str],
    click_rules: Sequence[SlideClickRule],
    mp4_path: str = "",
    audio_path: str = "",
    canvas_width: int = 1080,
    canvas_height: int = 1350,
) -> dict[str, str]:
    """
    Packages static PNG slides, optional MP4/audio assets, a click_map.json
    manifest, and a self-contained click-responsive HTML player into output_dir.
    """
    out_root = Path(output_dir)
    assets_dir = out_root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    copied_pngs: list[str] = []
    for idx, src in enumerate(png_paths, start=1):
        src_p = Path(src)
        if src_p.exists():
            dst_name = f"slide_{idx:02d}{src_p.suffix or '.png'}"
            dst_p = assets_dir / dst_name
            dst_p.write_bytes(src_p.read_bytes())
            copied_pngs.append(f"assets/{dst_name}")

    copied_mp4 = ""
    if mp4_path and Path(mp4_path).exists():
        mp4_src = Path(mp4_path)
        dst_mp4 = assets_dir / f"deck_media{mp4_src.suffix or '.mp4'}"
        dst_mp4.write_bytes(mp4_src.read_bytes())
        copied_mp4 = f"assets/{dst_mp4.name}"

    copied_audio = ""
    if audio_path and Path(audio_path).exists():
        aud_src = Path(audio_path)
        dst_aud = assets_dir / f"deck_audio{aud_src.suffix or '.mp3'}"
        dst_aud.write_bytes(aud_src.read_bytes())
        copied_audio = f"assets/{dst_aud.name}"

    manifest = {
        "canvas_width": canvas_width,
        "canvas_height": canvas_height,
        "slides": copied_pngs,
        "video": copied_mp4,
        "audio": copied_audio,
        "rules": [asdict(r) for r in click_rules],
    }

    manifest_file = out_root / "click_map.json"
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    html_content = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Interactive Click-Responsive Slide Deck</title>
  <style>
    body {
      margin: 0;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 14px;
      background: #0b0f19;
      color: #f8fafc;
      font-family: system-ui, -apple-system, sans-serif;
    }
    .viewer {
      position: relative;
      width: min(92vw, 440px);
      aspect-ratio: 1080 / 1350;
      border-radius: 16px;
      overflow: hidden;
      background: #111827;
      cursor: pointer;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.6);
    }
    .viewer img,
    .viewer video {
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }
    .drawer {
      display: none;
      position: absolute;
      inset: auto 12px 12px 12px;
      padding: 14px;
      border-radius: 12px;
      background: rgba(15, 23, 42, 0.95);
      border: 1px solid rgba(245, 158, 11, 0.7);
    }
    .drawer.active {
      display: block;
    }
    .controls {
      display: flex;
      gap: 10px;
      align-items: center;
    }
    button {
      padding: 8px 14px;
      border-radius: 8px;
      border: none;
      background: #f59e0b;
      color: #0f172a;
      font-weight: 700;
      cursor: pointer;
    }
  </style>
</head>
<body>
  <div id="viewer" class="viewer" title="Click on the slide to respond">
    <img id="slideImg" alt="Slide view" />
    <video id="deckVideo" style="display:none;" playsinline></video>
    <audio id="deckAudio"></audio>
    <div id="responseDrawer" class="drawer">
      <div id="drawerTitle" style="font-weight:700;margin-bottom:6px;"></div>
      <div id="drawerMsg" style="font-size:0.9rem;color:#e2e8f0;"></div>
    </div>
  </div>

  <div class="controls">
    <button id="prevBtn" type="button">Prev</button>
    <span id="slideCounter">1 / 1</span>
    <button id="nextBtn" type="button">Next</button>
  </div>

  <script>
    async function init() {
      const res = await fetch("click_map.json");
      const data = await res.json();
      const slides = data.slides || [];
      const rules = data.rules || [];
      let currentIdx = 0;

      const imgEl = document.getElementById("slideImg");
      const vidEl = document.getElementById("deckVideo");
      const audEl = document.getElementById("deckAudio");
      const drawer = document.getElementById("responseDrawer");
      const titleEl = document.getElementById("drawerTitle");
      const msgEl = document.getElementById("drawerMsg");
      const counterEl = document.getElementById("slideCounter");
      const viewer = document.getElementById("viewer");

      if (data.video) {
        imgEl.style.display = "none";
        vidEl.style.display = "block";
        vidEl.src = data.video;
        vidEl.controls = true;
      } else if (slides.length > 0) {
        imgEl.src = slides[0];
      }

      if (data.audio) {
        audEl.src = data.audio;
      }

      function renderCounter() {
        const total = data.video ? 1 : Math.max(1, slides.length);
        counterEl.textContent = `${currentIdx + 1} / ${total}`;
      }

      function activeRule() {
        if (data.video) {
          const t = vidEl.currentTime || 0;
          return rules.find(r => t >= r.start_sec && t <= r.end_sec) || rules[0] || null;
        }
        return rules.find(r => r.slide_number === currentIdx + 1) || null;
      }

      viewer.addEventListener("click", (ev) => {
        if (ev.target.tagName === "VIDEO") return;
        const rule = activeRule();
        if (!rule) return;

        if (rule.action_type === "open_url" && rule.target_value) {
          window.open(rule.target_value, "_blank", "noopener,noreferrer");
        } else if (rule.action_type === "copy_keyword" && rule.target_value) {
          navigator.clipboard?.writeText(rule.target_value);
          titleEl.textContent = rule.response_title || "Copied Trigger";
          msgEl.textContent = rule.response_message || `Copied keyword: ${rule.target_value}`;
          drawer.classList.add("active");
        } else {
          titleEl.textContent = rule.response_title || "Slide Action";
          msgEl.textContent = rule.response_message || rule.target_value || "";
          drawer.classList.add("active");
        }

        if (data.audio && audEl.paused) {
          audEl.play().catch(() => {});
        }
      });

      document.getElementById("prevBtn").addEventListener("click", () => {
        if (data.video || slides.length === 0) return;
        currentIdx = (currentIdx - 1 + slides.length) % slides.length;
        imgEl.src = slides[currentIdx];
        drawer.classList.remove("active");
        renderCounter();
      });

      document.getElementById("nextBtn").addEventListener("click", () => {
        if (data.video || slides.length === 0) return;
        currentIdx = (currentIdx + 1) % slides.length;
        imgEl.src = slides[currentIdx];
        drawer.classList.remove("active");
        renderCounter();
      });

      renderCounter();
    }
    init();
  </script>
</body>
</html>
"""
    html_file = out_root / "interactive_deck.html"
    html_file.write_text(html_content, encoding="utf-8")

    return {
        "output_dir": str(out_root),
        "manifest_path": str(manifest_file),
        "player_path": str(html_file),
    }
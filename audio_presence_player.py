from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Sequence


@dataclass
class AudioPresenceConfig:
    auto_render_after_sec: float = 10.0
    pause_if_cursor_away: bool = True
    away_grace_ms: int = 250
    next_slide_index: int = 1  # 0-based index into slides list
    cta_title: str = "Ready for the Next Step?"
    cta_message: str = "Tap to continue or open the resource."
    cta_url: str = ""
    cta_label: str = "Open Link →"


def build_audio_presence_player(
    output_dir: str,
    png_paths: Sequence[str],
    config: AudioPresenceConfig,
    audio_path: str = "",
    video_path: str = "",
    canvas_width: int = 1080,
    canvas_height: int = 1350,
) -> dict[str, str]:
    """
    Creates a standalone player bundle where reaching `auto_render_after_sec`
    in audio/video triggers rendering of the next slide/CTA overlay unless the
    cursor is away from the player (when `pause_if_cursor_away` is enabled).
    """
    out_root = Path(output_dir)
    assets_dir = out_root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    rel_slides: list[str] = []
    for idx, src in enumerate(png_paths, start=1):
        p = Path(src)
        if p.exists():
            dst_name = f"slide_{idx:02d}{p.suffix or '.png'}"
            (assets_dir / dst_name).write_bytes(p.read_bytes())
            rel_slides.append(f"assets/{dst_name}")

    rel_audio = ""
    if audio_path and Path(audio_path).exists():
        ap = Path(audio_path)
        dst_aud = f"deck_audio{ap.suffix or '.mp3'}"
        (assets_dir / dst_aud).write_bytes(ap.read_bytes())
        rel_audio = f"assets/{dst_aud}"

    rel_video = ""
    if video_path and Path(video_path).exists():
        vp = Path(video_path)
        dst_vid = f"deck_video{vp.suffix or '.mp4'}"
        (assets_dir / dst_vid).write_bytes(vp.read_bytes())
        rel_video = f"assets/{dst_vid}"

    manifest = {
        "canvas_width": canvas_width,
        "canvas_height": canvas_height,
        "slides": rel_slides,
        "audio": rel_audio,
        "video": rel_video,
        "presence": asdict(config),
    }
    manifest_file = out_root / "presence_manifest.json"
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    html_content = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Audio & Cursor-Presence Slide Player</title>
  <style>
    body {
      margin: 0;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 14px;
      background: #090d16;
      color: #f8fafc;
      font-family: system-ui, -apple-system, sans-serif;
    }
    .player {
      position: relative;
      width: min(92vw, 440px);
      aspect-ratio: 1080 / 1350;
      border-radius: 16px;
      overflow: hidden;
      background: #111827;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65);
      border: 2px solid #1e293b;
      transition: border-color 0.2s ease;
    }
    .player.cursor-inside {
      border-color: #38bdf8;
    }
    .player img,
    .player video {
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }
    .overlay-card {
      display: none;
      position: absolute;
      inset: auto 16px 16px 16px;
      padding: 16px;
      border-radius: 12px;
      background: rgba(15, 23, 42, 0.94);
      border: 1px solid rgba(245, 158, 11, 0.8);
    }
    .overlay-card.visible {
      display: block;
    }
    .overlay-card a {
      display: inline-block;
      margin-top: 10px;
      padding: 8px 14px;
      border-radius: 8px;
      background: #f59e0b;
      color: #0f172a;
      font-weight: 700;
      text-decoration: none;
    }
    .status-bar {
      font-size: 0.85rem;
      color: #94a3b8;
      display: flex;
      gap: 12px;
      align-items: center;
    }
    button {
      padding: 8px 14px;
      border-radius: 8px;
      border: none;
      background: #38bdf8;
      color: #082f49;
      font-weight: 700;
      cursor: pointer;
    }
  </style>
</head>
<body>
  <div id="player" class="player">
    <img id="slideImg" alt="Slide view" />
    <video id="deckVideo" style="display:none;" playsinline></video>
    <audio id="deckAudio"></audio>
    <div id="overlayCard" class="overlay-card">
      <div id="cardTitle" style="font-weight:700;font-size:1rem;"></div>
      <div id="cardMsg" style="margin-top:4px;font-size:0.9rem;color:#e2e8f0;"></div>
      <a id="cardLink" href="#" target="_blank" rel="noopener noreferrer" style="display:none;"></a>
    </div>
  </div>

  <div class="controls">
    <button id="playBtn" type="button">Play / Resume Audio</button>
  </div>
  <div class="status-bar">
    <span id="timeReadout">0.0s</span>
    <span id="cursorState">Cursor: Outside</span>
    <span id="renderState">State: Waiting</span>
  </div>

  <script>
    async function boot() {
      const res = await fetch("presence_manifest.json");
      const data = await res.json();
      const cfg = data.presence || {};
      const slides = data.slides || [];

      const player = document.getElementById("player");
      const imgEl = document.getElementById("slideImg");
      const vidEl = document.getElementById("deckVideo");
      const audEl = document.getElementById("deckAudio");
      const card = document.getElementById("overlayCard");
      const titleEl = document.getElementById("cardTitle");
      const msgEl = document.getElementById("cardMsg");
      const linkEl = document.getElementById("cardLink");
      const timeReadout = document.getElementById("timeReadout");
      const cursorState = document.getElementById("cursorState");
      const renderState = document.getElementById("renderState");
      const playBtn = document.getElementById("playBtn");

      if (slides.length > 0) {
        imgEl.src = slides[0];
      }
      if (data.video) {
        imgEl.style.display = "none";
        vidEl.style.display = "block";
        vidEl.src = data.video;
      }
      if (data.audio) {
        audEl.src = data.audio;
      }

      let cursorInside = false;
      let leaveTimer = null;
      let thresholdReached = false;
      let hasRendered = false;

      function setCursorPresence(inside) {
        if (leaveTimer) {
          clearTimeout(leaveTimer);
          leaveTimer = null;
        }
        if (inside) {
          cursorInside = true;
          player.classList.add("cursor-inside");
          cursorState.textContent = "Cursor: Inside";
          if (thresholdReached && !hasRendered) {
            executeAutoRender();
          }
        } else {
          const grace = Number(cfg.away_grace_ms ?? 250);
          leaveTimer = setTimeout(() => {
            cursorInside = false;
            player.classList.remove("cursor-inside");
            cursorState.textContent = "Cursor: Away";
          }, grace);
        }
      }

      player.addEventListener("pointerenter", () => setCursorPresence(true));
      player.addEventListener("pointermove", () => setCursorPresence(true));
      player.addEventListener("pointerleave", () => setCursorPresence(false));

      function executeAutoRender() {
        hasRendered = true;
        const targetSlideIdx = Number(cfg.next_slide_index ?? 1);
        if (!data.video && slides[targetSlideIdx]) {
          imgEl.src = slides[targetSlideIdx];
        }
        titleEl.textContent = cfg.cta_title || "Next Step";
        msgEl.textContent = cfg.cta_message || "";
        if (cfg.cta_url) {
          linkEl.href = cfg.cta_url;
          linkEl.textContent = cfg.cta_label || "Open Link →";
          linkEl.style.display = "inline-block";
        }
        card.classList.add("visible");
        renderState.textContent = "State: Rendered";
      }

      function checkAudioProgress(currentSec) {
        timeReadout.textContent = `${currentSec.toFixed(1)}s`;
        const threshold = Number(cfg.auto_render_after_sec ?? 10.0);
        if (currentSec >= threshold) {
          thresholdReached = true;
        }
        if (thresholdReached && !hasRendered) {
          const mustBeInside = Boolean(cfg.pause_if_cursor_away ?? true);
          if (!mustBeInside || cursorInside) {
            executeAutoRender();
          } else {
            renderState.textContent = "State: Held (Cursor Away)";
          }
        }
      }

      const mediaSource = data.video ? vidEl : audEl;
      mediaSource.addEventListener("timeupdate", () => {
        checkAudioProgress(mediaSource.currentTime || 0);
      });

      playBtn.addEventListener("click", async () => {
        try {
          await mediaSource.play();
        } catch (_) {}
      });
    }
    boot();
  </script>
</body>
</html>
"""
    html_file = out_root / "presence_player.html"
    html_file.write_text(html_content, encoding="utf-8")

    return {
        "output_dir": str(out_root),
        "manifest_path": str(manifest_file),
        "player_path": str(html_file),
    }
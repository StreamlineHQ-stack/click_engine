from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path
import re
from typing import Literal, Sequence
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

ActionType = Literal["open_url", "show_card", "copy_keyword"]


@dataclass
class HybridClickRule:
    slide_number: int
    action_type: ActionType
    target_value: str
    response_title: str = ""
    response_message: str = ""
    start_sec: float = 0.0
    end_sec: float = 9999.0


@dataclass
class HybridPresenceGate:
    auto_render_after_sec: float = 10.0
    pause_if_cursor_away: bool = True
    away_grace_ms: int = 250
    mobile_fallback_sec: float = 2.0
    next_slide_index: int = 1
    cta_title: str = "Take the Next Step"
    cta_message: str = "Tap to continue or open the link."
    cta_url: str = ""
    cta_label: str = "Open Link →"
    resume_audio_on_click: bool = True


@dataclass
class SocialFallbackBundle:
    destination_url: str
    tracked_url: str
    trigger_keyword: str
    caption_cta: str
    pinned_comment: str
    sticker_cue: str


@dataclass
class HybridInteractionManifest:
    canvas_width: int
    canvas_height: int
    slides: list[str]
    video: str
    audio: str
    presence: dict[str, object]
    rules: list[dict[str, object]]
    social_fallback: dict[str, str] | None = field(default=None)


def _normalize_url(raw_url: str) -> str:
    cleaned = raw_url.strip()
    if not cleaned:
        return ""
    if not cleaned.startswith(("http://", "https://")):
        cleaned = f"https://{cleaned}"
    parsed = urlparse(cleaned)
    return cleaned if parsed.netloc else ""


def _build_tracked_url(dest_url: str, campaign_slug: str, tracking_base_url: str = "") -> str:
    parsed = urlparse(dest_url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.setdefault("utm_source", "apexmorph_hybrid")
    query.setdefault("utm_medium", "slide_deck")
    query.setdefault("utm_campaign", campaign_slug)
    utm_url = urlunparse(parsed._replace(query=urlencode(query)))
    if tracking_base_url.strip():
        return f"{tracking_base_url.strip().rstrip('/')}/r/{campaign_slug}"
    return utm_url


def _derive_keyword(topic_hint: str) -> str:
    stopwords = {"THIS", "THAT", "WITH", "FROM", "YOUR", "HAVE", "WILL", "INTO", "MORE", "SLIDE"}
    words = [w for w in re.findall(r"[A-Za-z]{4,}", topic_hint.upper()) if w not in stopwords]
    return words[0] if words else "ACCESS"


def build_social_fallback(
    destination_url: str,
    topic_hint: str = "",
    cta_label: str = "",
    tracking_base_url: str = "",
) -> SocialFallbackBundle | None:
    clean_dest = _normalize_url(destination_url)
    if not clean_dest:
        return None
    slug = f"h_{hashlib.sha256(f'{topic_hint}|{clean_dest}'.encode('utf-8')).hexdigest()[:10]}"
    tracked = _build_tracked_url(clean_dest, slug, tracking_base_url)
    keyword = _derive_keyword(topic_hint)
    label = cta_label.strip() or f"Get {keyword.title()} →"
    return SocialFallbackBundle(
        destination_url=clean_dest,
        tracked_url=tracked,
        trigger_keyword=keyword,
        caption_cta=f"{label}\nLink: {tracked}\nOr comment \"{keyword}\" below.",
        pinned_comment=f"Resource link: {tracked}",
        sticker_cue=f"Align native link sticker with final CTA zone -> {tracked}",
    )


def build_hybrid_package(
    output_dir: str,
    png_paths: Sequence[str],
    presence: HybridPresenceGate,
    click_rules: Sequence[HybridClickRule],
    audio_path: str = "",
    video_path: str = "",
    topic_hint: str = "",
    tracking_base_url: str = "",
    canvas_width: int = 1080,
    canvas_height: int = 1350,
) -> dict[str, str]:
    """
    Creates a portable hybrid package combining static PNGs, optional audio/video,
    audio-threshold + cursor-presence gating, click handlers, and social-feed fallbacks.
    """
    out_root = Path(output_dir)
    assets_dir = out_root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    rel_slides: list[str] = []
    for idx, src in enumerate(png_paths, start=1):
        p = Path(src)
        if p.exists():
            name = f"slide_{idx:02d}{p.suffix or '.png'}"
            (assets_dir / name).write_bytes(p.read_bytes())
            rel_slides.append(f"assets/{name}")

    rel_audio = ""
    if audio_path and Path(audio_path).exists():
        ap = Path(audio_path)
        name = f"deck_audio{ap.suffix or '.mp3'}"
        (assets_dir / name).write_bytes(ap.read_bytes())
        rel_audio = f"assets/{name}"

    rel_video = ""
    if video_path and Path(video_path).exists():
        vp = Path(video_path)
        name = f"deck_video{vp.suffix or '.mp4'}"
        (assets_dir / name).write_bytes(vp.read_bytes())
        rel_video = f"assets/{name}"

    fallback = build_social_fallback(
        destination_url=presence.cta_url,
        topic_hint=topic_hint,
        cta_label=presence.cta_label,
        tracking_base_url=tracking_base_url,
    )

    manifest = HybridInteractionManifest(
        canvas_width=canvas_width,
        canvas_height=canvas_height,
        slides=rel_slides,
        video=rel_video,
        audio=rel_audio,
        presence=asdict(presence),
        rules=[asdict(r) for r in click_rules],
        social_fallback=asdict(fallback) if fallback else None,
    )

    manifest_path = out_root / "hybrid_interaction_manifest.json"
    manifest_path.write_text(json.dumps(asdict(manifest), indent=2), encoding="utf-8")

    html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Hybrid Presence & Click Slide Player</title>
  <style>
    body {
      margin: 0;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 12px;
      background: #090d16;
      color: #f8fafc;
      font-family: system-ui, -apple-system, sans-serif;
    }
    .stage {
      position: relative;
      width: min(92vw, 440px);
      aspect-ratio: 1080 / 1350;
      border-radius: 16px;
      overflow: hidden;
      background: #111827;
      border: 2px solid #1e293b;
      cursor: pointer;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65);
    }
    .stage.cursor-present {
      border-color: #38bdf8;
    }
    .stage img, .stage video {
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }
    .cta-card {
      display: none;
      position: absolute;
      inset: auto 14px 14px 14px;
      padding: 16px;
      border-radius: 12px;
      background: rgba(15, 23, 42, 0.96);
      border: 1px solid rgba(245, 158, 11, 0.85);
    }
    .cta-card.visible {
      display: block;
    }
    .cta-card a {
      display: inline-block;
      margin-top: 10px;
      padding: 8px 14px;
      border-radius: 8px;
      background: #f59e0b;
      color: #0f172a;
      font-weight: 700;
      text-decoration: none;
    }
    .controls, .telemetry {
      display: flex;
      gap: 10px;
      align-items: center;
      flex-wrap: wrap;
      justify-content: center;
      font-size: 0.85rem;
      color: #94a3b8;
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
  <div id="stage" class="stage">
    <img id="slideImg" alt="Slide visual" />
    <video id="deckVideo" style="display:none;" playsinline></video>
    <audio id="deckAudio"></audio>
    <div id="ctaCard" class="cta-card">
      <div id="ctaTitle" style="font-weight:700;font-size:1rem;"></div>
      <div id="ctaMsg" style="margin-top:4px;font-size:0.9rem;color:#e2e8f0;"></div>
      <a id="ctaLink" href="#" target="_blank" rel="noopener noreferrer" style="display:none;"></a>
    </div>
  </div>

  <div class="controls">
    <button id="playBtn" type="button">Play / Resume</button>
    <button id="prevBtn" type="button">Prev</button>
    <span id="counter">1 / 1</span>
    <button id="nextBtn" type="button">Next</button>
  </div>
  <div class="telemetry">
    <span id="tPos">0.0s</span>
    <span id="pState">Presence: Detecting</span>
    <span id="rState">Render: Idle</span>
  </div>

  <script>
    async function run() {
      const res = await fetch("hybrid_interaction_manifest.json");
      const data = await res.json();
      const cfg = data.presence || {};
      const slides = data.slides || [];
      const rules = data.rules || [];
      const fallbackUrl = (data.social_fallback && data.social_fallback.tracked_url) || cfg.cta_url || "";

      const stage = document.getElementById("stage");
      const imgEl = document.getElementById("slideImg");
      const vidEl = document.getElementById("deckVideo");
      const audEl = document.getElementById("deckAudio");
      const card = document.getElementById("ctaCard");
      const titleEl = document.getElementById("ctaTitle");
      const msgEl = document.getElementById("ctaMsg");
      const linkEl = document.getElementById("ctaLink");
      const tPos = document.getElementById("tPos");
      const pState = document.getElementById("pState");
      const rState = document.getElementById("rState");
      const counter = document.getElementById("counter");

      let idx = 0;
      let cursorInside = false;
      let isTouchDevice = false;
      let leaveTimer = null;
      let mobileTimer = null;
      let thresholdMet = false;
      let rendered = false;

      if (slides.length > 0) imgEl.src = slides[0];
      if (data.video) {
        imgEl.style.display = "none";
        vidEl.style.display = "block";
        vidEl.src = data.video;
        vidEl.controls = true;
      }
      if (data.audio) audEl.src = data.audio;

      const media = data.video ? vidEl : audEl;

      function updateCounter() {
        const total = data.video ? 1 : Math.max(1, slides.length);
        counter.textContent = `${idx + 1} / ${total}`;
      }

      function renderNextState() {
        if (rendered) return;
        rendered = true;
        const targetIdx = Number(cfg.next_slide_index ?? 1);
        if (!data.video && slides[targetIdx]) {
          idx = targetIdx;
          imgEl.src = slides[idx];
          updateCounter();
        }
        titleEl.textContent = cfg.cta_title || "Next Step";
        msgEl.textContent = cfg.cta_message || "";
        const href = cfg.cta_url || fallbackUrl;
        if (href) {
          linkEl.href = href;
          linkEl.textContent = cfg.cta_label || "Open Link →";
          linkEl.style.display = "inline-block";
        }
        card.classList.add("visible");
        rState.textContent = "Render: Active";
      }

      function evaluateGate() {
        if (!thresholdMet || rendered) return;
        const pauseAway = Boolean(cfg.pause_if_cursor_away ?? true);
        if (!pauseAway || cursorInside || isTouchDevice) {
          renderNextState();
        } else {
          rState.textContent = "Render: Held (Cursor Away)";
        }
      }

      function markPresent() {
        if (leaveTimer) {
          clearTimeout(leaveTimer);
          leaveTimer = null;
        }
        cursorInside = true;
        stage.classList.add("cursor-present");
        pState.textContent = isTouchDevice ? "Presence: Touch Active" : "Presence: Cursor Inside";
        evaluateGate();
      }

      function markAway() {
        if (isTouchDevice) return;
        const grace = Number(cfg.away_grace_ms ?? 250);
        leaveTimer = setTimeout(() => {
          cursorInside = false;
          stage.classList.remove("cursor-present");
          pState.textContent = "Presence: Cursor Away";
        }, grace);
      }

      stage.addEventListener("pointerenter", (e) => {
        if (e.pointerType === "touch") isTouchDevice = true;
        markPresent();
      });
      stage.addEventListener("pointermove", (e) => {
        if (e.pointerType === "touch") isTouchDevice = true;
        markPresent();
      });
      stage.addEventListener("pointerleave", markAway);

      stage.addEventListener("click", (ev) => {
        if (ev.target.tagName === "A" || ev.target.tagName === "VIDEO") return;
        if (cfg.resume_audio_on_click && media && media.paused) {
          media.play().catch(() => {});
        }
        const t = media ? (media.currentTime || 0) : 0;
        const matched = data.video
          ? rules.find(r => t >= Number(r.start_sec ?? 0) && t <= Number(r.end_sec ?? 999999)) || rules[0]
          : rules.find(r => Number(r.slide_number) === idx + 1) || rules[0];

        if (!matched) {
          renderNextState();
          return;
        }
        if (matched.action_type === "open_url" && matched.target_value) {
          window.open(matched.target_value, "_blank", "noopener,noreferrer");
        } else if (matched.action_type === "copy_keyword" && matched.target_value) {
          navigator.clipboard?.writeText(matched.target_value);
          titleEl.textContent = matched.response_title || "Copied Keyword";
          msgEl.textContent = matched.response_message || `Copied: ${matched.target_value}`;
          card.classList.add("visible");
        } else {
          titleEl.textContent = matched.response_title || "Slide Response";
          msgEl.textContent = matched.response_message || matched.target_value || "";
          card.classList.add("visible");
        }
      });

      if (media) {
        media.addEventListener("timeupdate", () => {
          const cur = media.currentTime || 0;
          tPos.textContent = `${cur.toFixed(1)}s`;
          if (cur >= Number(cfg.auto_render_after_sec ?? 10.0)) {
            thresholdMet = true;
            if (isTouchDevice && !mobileTimer && !rendered) {
              const fbSec = Number(cfg.mobile_fallback_sec ?? 2.0) * 1000;
              mobileTimer = setTimeout(evaluateGate, fbSec);
            } else {
              evaluateGate();
            }
          }
        });
      }

      document.getElementById("playBtn").addEventListener("click", () => {
        if (media) media.play().catch(() => {});
      });
      document.getElementById("prevBtn").addEventListener("click", () => {
        if (data.video || !slides.length) return;
        idx = (idx - 1 + slides.length) % slides.length;
        imgEl.src = slides[idx];
        updateCounter();
      });
      document.getElementById("nextBtn").addEventListener("click", () => {
        if (data.video || !slides.length) return;
        idx = (idx + 1) % slides.length;
        imgEl.src = slides[idx];
        updateCounter();
      });

      updateCounter();
    }
    run();
  </script>
</body>
</html>
"""
    player_path = out_root / "hybrid_player.html"
    player_path.write_text(html, encoding="utf-8")

    return {
        "output_dir": str(out_root),
        "manifest_path": str(manifest_path),
        "player_path": str(player_path),
    }
from __future__ import annotations

from dataclasses import dataclass, replace
from urllib.parse import urlparse

from slide_spec import SlideSpec


@dataclass
class CTALinkSpec:
    label: str
    url: str
    bbox: tuple[int, int, int, int] = (0, 0, 0, 0)


def normalize_url(raw_url: str) -> str:
    cleaned = raw_url.strip()
    if not cleaned:
        return ""
    if not cleaned.startswith(("http://", "https://")):
        cleaned = f"https://{cleaned}"
    parsed = urlparse(cleaned)
    return cleaned if parsed.netloc else ""


def suggest_cta_label(prompt_or_goal: str, url: str) -> str:
    clean_url = normalize_url(url)
    domain = urlparse(clean_url).netloc.removeprefix("www.") if clean_url else "resource"
    lowered = prompt_or_goal.lower()

    if any(k in lowered for k in ("audit", "wireframe", "review")):
        return f"Claim Your Free Audit ({domain}) →"
    if any(k in lowered for k in ("template", "toolkit", "checklist", "guide", "free")):
        return f"Get the Free Resource ({domain}) →"
    if any(k in lowered for k in ("book", "call", "dm", "coach", "session")):
        return f"Book Your Next Step ({domain}) →"
    return f"Explore More at {domain} →"


def attach_cta_link_to_final_slide(
    specs: list[SlideSpec],
    url: str,
    custom_label: str = "",
    context_text: str = "",
    use_smart_label: bool = True,
) -> tuple[list[SlideSpec], CTALinkSpec | None]:
    valid_url = normalize_url(url)
    if not specs or not valid_url:
        return specs, None

    label = custom_label.strip()
    if not label:
        label = (
            suggest_cta_label(context_text, valid_url)
            if use_smart_label
            else f"Visit {valid_url} →"
        )

    updated = [replace(s, advisory_notes=list(s.advisory_notes)) for s in specs]
    last_idx = len(updated) - 1
    last_slide = updated[last_idx]

    cta_body_addition = f"\n\n{label}\n{valid_url}"
    new_body = f"{last_slide.body.rstrip()}{cta_body_addition}".strip()
    notes = list(last_slide.advisory_notes)
    if use_smart_label:
        notes.append(f"CTA link added on final slide with contextual label '{label}'.")

    updated[last_idx] = replace(
        last_slide,
        body=new_body,
        highlight_phrase=last_slide.highlight_phrase or label,
        advisory_notes=notes,
    )

    # Default bottom-left CTA placement zone on a 1080x1350 slide
    cta_spec = CTALinkSpec(
        label=label,
        url=valid_url,
        bbox=(80, 1080, 1000, 1220),
    )
    return updated, cta_spec
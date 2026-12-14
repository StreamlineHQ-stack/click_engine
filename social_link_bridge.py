from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


@dataclass
class SocialLinkBridgeSpec:
    destination_url: str
    tracked_url: str
    cta_label: str
    trigger_keyword: str
    caption_cta_block: str
    pinned_comment: str
    sticker_hint: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def _normalize_url(raw_url: str) -> str:
    cleaned = raw_url.strip()
    if not cleaned:
        return ""
    if not cleaned.startswith(("http://", "https://")):
        cleaned = f"https://{cleaned}"
    parsed = urlparse(cleaned)
    return cleaned if parsed.netloc else ""


def _append_utm(url: str, campaign_slug: str) -> str:
    parsed = urlparse(url)
    query_pairs = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query_pairs.setdefault("utm_source", "apexmorph_deck")
    query_pairs.setdefault("utm_medium", "social_cta")
    query_pairs.setdefault("utm_campaign", campaign_slug)
    new_query = urlencode(query_pairs)
    return urlunparse(parsed._replace(query=new_query))


def _derive_keyword(topic_text: str) -> str:
    tokens = re.findall(r"[A-Za-z]{4,}", topic_text.upper())
    stopwords = {"THIS", "THAT", "WITH", "FROM", "YOUR", "HAVE", "WILL", "INTO", "MORE", "SLIDE"}
    candidates = [t for t in tokens if t not in stopwords]
    return candidates[0] if candidates else "LINK"


def build_social_link_bridge(
    destination_url: str,
    topic_or_goal: str = "",
    custom_label: str = "",
    tracking_base_url: str = "",
) -> SocialLinkBridgeSpec | None:
    """
    Creates a standalone conversion & link-handoff spec for slides/videos posted
    on feeds where image or video pixels cannot be directly clicked.
    """
    clean_dest = _normalize_url(destination_url)
    if not clean_dest:
        return None

    slug_source = f"{topic_or_goal}|{clean_dest}".encode("utf-8")
    campaign_slug = f"deck_{hashlib.sha256(slug_source).hexdigest()[:10]}"
    utm_dest = _append_utm(clean_dest, campaign_slug)

    if tracking_base_url.strip():
        base = tracking_base_url.strip().rstrip("/")
        tracked = f"{base}/r/{campaign_slug}"
    else:
        tracked = utm_dest

    keyword = _derive_keyword(topic_or_goal)
    label = custom_label.strip() or f"Get {keyword.title()} Access →"

    caption_cta_block = (
        f"{label}\n"
        f"Link: {tracked}\n"
        f"Or comment \"{keyword}\" below and grab it directly."
    )
    pinned_comment = f"Direct link mentioned in the final slide: {tracked}"
    sticker_hint = f"Place native link sticker over CTA button -> {tracked}"

    return SocialLinkBridgeSpec(
        destination_url=clean_dest,
        tracked_url=tracked,
        cta_label=label,
        trigger_keyword=keyword,
        caption_cta_block=caption_cta_block,
        pinned_comment=pinned_comment,
        sticker_hint=sticker_hint,
    )
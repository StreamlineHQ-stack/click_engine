from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re


@dataclass
class KeywordCampaignRecord:
    asset_id: str
    keyword: str
    topic_hint: str = ""
    destination_url: str = ""
    tracked_url: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass
class LoggedResponse:
    keyword: str
    responder_handle: str = ""
    raw_comment: str = ""
    matched_asset_id: str = ""
    logged_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


def generate_asset_keyword(
    asset_id: str,
    topic_hint: str = "",
    prefix_override: str = "",
) -> str:
    """
    Builds a unique, easy-to-type comment keyword bound to a specific asset,
    such as 'AUDIT7K' or 'COACH3B'.
    """
    stopwords = {
        "THIS", "THAT", "WITH", "FROM", "YOUR", "HAVE", "WILL",
        "INTO", "MORE", "SLIDE", "DECK", "VIDEO", "AUDIO",
    }
    if prefix_override.strip():
        prefix = re.sub(r"[^A-Za-z]", "", prefix_override.upper())[:6] or "GO"
    else:
        tokens = [
            w for w in re.findall(r"[A-Za-z]{3,}", topic_hint.upper())
            if w not in stopwords
        ]
        prefix = (tokens[0][:6] if tokens else "GET")

    digest = hashlib.sha256(f"{asset_id}|{topic_hint}".encode("utf-8")).hexdigest()
    suffix = digest[:3].upper()
    return f"{prefix}{suffix}"


def extract_keyword_from_comment(
    comment_text: str,
    known_keywords: list[str],
) -> str | None:
    """
    Matches a comment against known asset keywords (case-insensitive, word/token aware).
    """
    normalized_comment = comment_text.upper()
    tokens = set(re.findall(r"[A-Z0-9_]+", normalized_comment))

    for kw in known_keywords:
        clean_kw = kw.strip().upper()
        if not clean_kw:
            continue
        if clean_kw in tokens or clean_kw in normalized_comment.replace(" ", ""):
            return clean_kw
    return None


class KeywordAttributionStore:
    """
    Tracks asset-to-keyword mappings and logged comment/DM responses so you
    can analyze which slide deck or video drove the highest engagement.
    """

    def __init__(self, store_path: str = "keyword_attribution.json") -> None:
        self.store_path = Path(store_path)
        self.campaigns: dict[str, KeywordCampaignRecord] = {}
        self.responses: list[LoggedResponse] = []
        self._load()

    def _load(self) -> None:
        if not self.store_path.exists():
            return
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            for item in data.get("campaigns", []):
                rec = KeywordCampaignRecord(**item)
                self.campaigns[rec.keyword.upper()] = rec
            for resp in data.get("responses", []):
                self.responses.append(LoggedResponse(**resp))
        except (OSError, TypeError, ValueError, json.JSONDecodeError):
            pass

    def save(self) -> str:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "campaigns": [asdict(c) for c in self.campaigns.values()],
            "responses": [asdict(r) for r in self.responses],
        }
        self.store_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return str(self.store_path)

    def register_asset_keyword(
        self,
        asset_id: str,
        topic_hint: str = "",
        destination_url: str = "",
        tracked_url: str = "",
        prefix_override: str = "",
    ) -> KeywordCampaignRecord:
        kw = generate_asset_keyword(asset_id, topic_hint, prefix_override)
        record = KeywordCampaignRecord(
            asset_id=asset_id,
            keyword=kw,
            topic_hint=topic_hint,
            destination_url=destination_url,
            tracked_url=tracked_url,
        )
        self.campaigns[kw] = record
        self.save()
        return record

    def log_comment(
        self,
        comment_text: str,
        responder_handle: str = "",
    ) -> LoggedResponse | None:
        matched_kw = extract_keyword_from_comment(
            comment_text, list(self.campaigns.keys())
        )
        if not matched_kw:
            return None
        camp = self.campaigns[matched_kw]
        entry = LoggedResponse(
            keyword=matched_kw,
            responder_handle=responder_handle.strip(),
            raw_comment=comment_text.strip(),
            matched_asset_id=camp.asset_id,
        )
        self.responses.append(entry)
        self.save()
        return entry

    def analyze_by_keyword(self) -> list[dict[str, object]]:
        """
        Returns response counts and metadata per keyword/asset, sorted highest first.
        """
        counts = Counter(r.keyword.upper() for r in self.responses)
        summary: list[dict[str, object]] = []

        for kw, camp in self.campaigns.items():
            total = counts.get(kw, 0)
            summary.append(
                {
                    "keyword": kw,
                    "asset_id": camp.asset_id,
                    "topic_hint": camp.topic_hint,
                    "response_count": total,
                    "tracked_url": camp.tracked_url or camp.destination_url,
                }
            )

        summary.sort(key=lambda row: int(row["response_count"]), reverse=True)
        return summary
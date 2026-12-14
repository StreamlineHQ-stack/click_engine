from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from typing import Any

from keyword_tracker import KeywordAttributionStore


@dataclass
class AutoTriggerResponse:
    matched: bool
    keyword: str = ""
    asset_id: str = ""
    interactive_page_url: str = ""
    dm_reply_text: str = ""
    responder_handle: str = ""


def handle_incoming_social_event(
    store: KeywordAttributionStore,
    message_text: str,
    responder_handle: str = "",
    reply_template: str = "Here is the interactive page you requested: {url}",
) -> AutoTriggerResponse:
    """
    Matches an incoming comment or DM against registered asset keywords,
    logs the attribution event, and builds the automated DM reply payload
    pointing directly to the interactive page.
    """
    logged = store.log_comment(
        comment_text=message_text,
        responder_handle=responder_handle,
    )
    if not logged:
        return AutoTriggerResponse(matched=False)

    campaign = store.campaigns.get(logged.keyword.upper())
    target_url = ""
    if campaign:
        target_url = campaign.tracked_url or campaign.destination_url

    dm_text = reply_template.format(
        url=target_url,
        keyword=logged.keyword,
        handle=responder_handle,
    )

    return AutoTriggerResponse(
        matched=True,
        keyword=logged.keyword,
        asset_id=logged.matched_asset_id,
        interactive_page_url=target_url,
        dm_reply_text=dm_text,
        responder_handle=responder_handle,
    )


def export_webhook_routing_rules(
    store: KeywordAttributionStore,
    reply_template: str = "Here is your interactive deck: {url}",
) -> str:
    """
    Exports all active keyword -> interactive page routing rules as JSON
    for webhook runners or DM automation connectors.
    """
    rules: list[dict[str, Any]] = []
    for kw, camp in store.campaigns.items():
        url = camp.tracked_url or camp.destination_url
        rules.append(
            {
                "trigger_keyword": kw,
                "asset_id": camp.asset_id,
                "interactive_page_url": url,
                "auto_dm_message": reply_template.format(url=url, keyword=kw),
            }
        )
    return json.dumps({"routes": rules}, indent=2)
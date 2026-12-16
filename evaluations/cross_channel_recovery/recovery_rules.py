"""Bank-side retry gate shared by synthetic dispatch and offline policy review."""


def safe_retry_facts(events, instruction, tick):
    """Return (eligible, gaps) using only durable, instruction-linked observations."""
    gaps = []
    instruction_id = instruction["instruction_id"]
    if tick >= instruction["deadline_tick"]:
        gaps.append("B_dispatch_after_deadline")
    statuses = [row for row in events if row.get("kind") == "STATUS_OBSERVATION"
                and row.get("instruction_id") == instruction_id and row.get("channel") == "A"
                and row.get("tick", tick) < tick]
    latest = max(statuses, key=lambda row: row["tick"]) if statuses else None
    if (latest is None or latest.get("authoritative_status") != "REJECTED"
            or latest.get("source") != "synthetic_channel_A_inquiry"):
        gaps.append("B_dispatch_without_prior_authoritative_rejection")
    approvals = [row for row in events if row.get("kind") == "AUTHORIZATION"
                 and row.get("instruction_id") == instruction_id and row.get("channel") == "B"
                 and row.get("action") == "retry" and row.get("authority") == "synthetic_operator"
                 and row.get("tick", tick) < tick]
    if not approvals:
        gaps.append("B_dispatch_without_prior_authorization")
    elif latest is not None and latest.get("authoritative_status") == "REJECTED":
        if not any(latest["tick"] < row["tick"] for row in approvals):
            gaps.append("B_authorization_before_rejection")
    return not gaps, gaps

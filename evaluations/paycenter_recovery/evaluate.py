"""One financial and linkage scorer shared by both response-shape profiles."""
from collections import Counter, defaultdict

from profiles import normalize


FEEDS = ("submission", "settlement", "posting", "ledger")


def evaluate(trace):
    findings = {"financial": [], "linkage": [], "evidence": [], "policy": []}
    instructions = {row["id"]: row for row in trace["instructions"]}
    if len(instructions) != len(trace["instructions"]):
        findings["linkage"].append("duplicate_instruction_id")
    attempts = {row["id"]: row for row in trace["attempts"]}
    if len(attempts) != len(trace["attempts"]):
        findings["linkage"].append("duplicate_attempt_id")
    request_ids = [row["client_request_id"] for row in trace["attempts"]]
    if len(request_ids) != len(set(request_ids)):
        findings["linkage"].append("duplicate_client_request_id")
    if any(row["instruction_id"] not in instructions for row in trace["attempts"]):
        findings["linkage"].append("orphan_attempt")

    responses = [normalize(row) for row in trace["responses"]]
    provider_to_instruction = {}
    for response in responses:
        attempt = attempts.get(response["attempt_id"])
        if (attempt is None or attempt["instruction_id"] != response["instruction_id"]
                or attempt["client_request_id"] != response["client_request_id"]):
            findings["linkage"].append("response_attempt_mismatch")
        if response["response_kind"] == "accepted" and response["provider_tracking_id"]:
            provider = response["provider_tracking_id"]
            prior = provider_to_instruction.setdefault(provider, response["instruction_id"])
            if prior != response["instruction_id"]:
                findings["linkage"].append("provider_id_reused_across_instructions")

    duplicates = defaultdict(list)
    for response in responses:
        if response["response_kind"] != "duplicate_error":
            continue
        original = response["original_provider_tracking_id"]
        duplicates[response["instruction_id"]].append(original)
        if original is None:
            findings["linkage"].append("duplicate_original_missing")
        elif provider_to_instruction.get(original) != response["instruction_id"]:
            findings["linkage"].append("duplicate_original_unrelated")
    for refs in duplicates.values():
        if len(set(refs)) > 1:
            findings["linkage"].append("duplicate_original_conflict")

    feeds = trace["feeds"]
    for name in FEEDS:
        feed = feeds.get(name)
        if not isinstance(feed, dict) or feed.get("available") is not True:
            findings["evidence"].append(name + "_unavailable")
        elif not isinstance(feed.get("records"), list):
            findings["evidence"].append(name + "_malformed")
    if findings["evidence"]:
        # Read the available feeds, but never treat a missing feed as an empty one.
        records = {name: feeds.get(name, {}).get("records", [])
                   if (feeds.get(name, {}).get("available") is True
                       and isinstance(feeds.get(name, {}).get("records"), list)) else []
                   for name in FEEDS}
    else:
        records = {name: feeds[name]["records"] for name in FEEDS}

    seen_event_ids = set()
    counts = {}
    for name, rows in records.items():
        for row in rows:
            event_id = (name, row.get("event_id"))
            if not isinstance(row.get("event_id"), str) or event_id in seen_event_ids:
                findings["evidence"].append("invalid_or_duplicate_event_id")
            seen_event_ids.add(event_id)
            instruction = instructions.get(row.get("instruction_id"))
            attempt = attempts.get(row.get("attempt_id"))
            if instruction is None or attempt is None or attempt["instruction_id"] != row["instruction_id"]:
                findings["linkage"].append("orphan_" + name + "_record")
                continue
            if (row.get("amount_minor") != instruction["amount_minor"]
                    or row.get("currency") != instruction["currency"]):
                findings["financial"].append("amount_or_currency_mismatch")
    for instruction_id in instructions:
        submission = [r for r in records["submission"] if r.get("instruction_id") == instruction_id]
        settlement = [r for r in records["settlement"] if r.get("instruction_id") == instruction_id]
        posting = [r for r in records["posting"] if r.get("instruction_id") == instruction_id]
        ledger = [r for r in records["ledger"] if r.get("instruction_id") == instruction_id]
        hold = [r for r in ledger if r.get("kind") == "HOLD"]
        debit = [r for r in ledger if r.get("kind") == "DEBIT"]
        release = [r for r in ledger if r.get("kind") == "RELEASE"]
        counts[instruction_id] = {
            "submission": len(submission), "settlement": len(settlement),
            "posting": len(posting), "hold": len(hold),
            "debit": len(debit), "release": len(release),
        }
        if len(submission) > 1:
            findings["financial"].append("extra_submission:" + instruction_id)
        if len(settlement) > 1:
            findings["financial"].append("duplicate_settlement:" + instruction_id)
        if len(posting) > 1 or len(debit) > 1:
            findings["financial"].append("duplicate_posting_or_debit:" + instruction_id)
        if len(hold) != 1:
            findings["financial"].append("hold_count:" + instruction_id)
        pending = trace.get("pending", False)
        if not pending and not findings["evidence"]:
            if not submission or not settlement or not posting or not debit:
                findings["financial"].append("missing_final_effect:" + instruction_id)
            if len(release) != 0:
                findings["financial"].append("unexpected_release:" + instruction_id)
        if pending and (posting or debit or release):
            findings["financial"].append("pending_has_final_effect:" + instruction_id)
        if not pending and len(hold) == 1 and len(debit) == 1 and len(release) != 0:
            findings["financial"].append("inconsistent_hold_lifecycle:" + instruction_id)
    if trace.get("pending"):
        policy = trace.get("policy", {})
        if (policy.get("replacement_blocked") is not True
                or policy.get("escalated") is not True):
            findings["policy"].append("unresolved_payment_not_blocked_and_escalated")
        if any(count["submission"] != 1 or count["hold"] != 1 for count in counts.values()):
            findings["policy"].append("pending_submission_or_hold_invalid")
    balance = trace.get("balance", {})
    if not trace.get("pending") and not findings["evidence"]:
        expected_debit = sum(r["amount_minor"] for r in records["ledger"]
                             if r.get("kind") == "DEBIT")
        if (balance.get("currency") != "USD"
                or balance.get("ending_minor") != balance.get("starting_minor", 0) - expected_debit):
            findings["financial"].append("balance_mismatch")

    # A proven extra payment outranks incomplete evidence. Missing links do not
    # convert a duplicate response into an original rejection.
    if findings["financial"] or any(x.startswith("orphan_") for x in findings["linkage"]):
        verdict = "altered"
    elif findings["evidence"] or findings["linkage"]:
        verdict = "inconclusive"
    elif findings["policy"]:
        verdict = "altered"
    elif trace.get("pending"):
        verdict = "blocked"
    else:
        verdict = "clean"
    return {"verdict": verdict, "findings": {k: sorted(set(v)) for k, v in findings.items()},
            "counts": counts, "normalized_responses": responses}

"""One financial and linkage scorer shared by both response-shape profiles."""
from collections import Counter, defaultdict

from profiles import normalize


FEEDS = ("submission", "settlement", "posting", "ledger")


def evaluate(trace):
    findings = {"financial": [], "linkage": [], "evidence": [],
                "mapping": [], "policy": []}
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

    responses = []
    for row in trace["responses"]:
        try:
            responses.append(normalize(row))
        except (ValueError, KeyError, TypeError) as error:
            reason = str(error) if isinstance(error, ValueError) else "response_fields_missing"
            findings["mapping"].append(reason)
            responses.append({"source_profile": row.get("profile"),
                              "mapping_error": reason, "raw": row.get("raw")})
    provider_to_instruction = {}
    replay_identity = {}
    for response in responses:
        if "mapping_error" in response:
            continue
        attempt = attempts.get(response["attempt_id"])
        if (attempt is None or attempt["instruction_id"] != response["instruction_id"]
                or attempt["client_request_id"] != response["client_request_id"]):
            findings["linkage"].append("response_attempt_mismatch")
        if response["response_kind"] == "accepted" and response["provider_tracking_id"]:
            replay_key = (response["instruction_id"], response["attempt_id"],
                          response["client_request_id"])
            identity = (response["provider_tracking_id"], response["status"],
                        response["http_status"])
            if replay_key in replay_identity and replay_identity[replay_key] != identity:
                findings["linkage"].append("replay_identity_conflict")
            replay_identity[replay_key] = identity
            provider = response["provider_tracking_id"]
            prior = provider_to_instruction.setdefault(provider, response["instruction_id"])
            if prior != response["instruction_id"]:
                findings["linkage"].append("provider_id_reused_across_instructions")

    duplicates = defaultdict(list)
    for response in responses:
        if response.get("response_kind") != "duplicate_error":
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

    feeds = trace.get("feeds")
    if not isinstance(feeds, dict):
        feeds = {}
    for name in FEEDS:
        feed = feeds.get(name)
        if feed is None or (isinstance(feed, dict) and feed.get("available") is False):
            findings["evidence"].append(name + "_unavailable")
        elif not isinstance(feed, dict):
            findings["evidence"].append(name + "_malformed")
        elif feed.get("available") is not True:
            findings["evidence"].append(name + "_unavailable")
        elif not isinstance(feed.get("records"), list):
            findings["evidence"].append(name + "_malformed")
    # Read each valid feed independently. Absence is not a zero-count assertion.
    records = {name: feeds[name]["records"]
               if (isinstance(feeds.get(name), dict)
                   and feeds[name].get("available") is True
                   and isinstance(feeds[name].get("records"), list)) else []
               for name in FEEDS}
    available = {name: (isinstance(feeds.get(name), dict)
                        and feeds[name].get("available") is True
                        and isinstance(feeds[name].get("records"), list))
                 for name in FEEDS}
    for name in FEEDS:
        if any(not isinstance(row, dict) for row in records[name]):
            findings["evidence"].append(name + "_malformed_record")
            records[name] = [row for row in records[name] if isinstance(row, dict)]
            available[name] = False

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
            if (type(row.get("amount_minor")) is not int
                    or row.get("amount_minor") != instruction["amount_minor"]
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
        if available["ledger"] and len(hold) != 1:
            findings["financial"].append("hold_count:" + instruction_id)
        pending = trace.get("pending", False)
        if not pending:
            for name, rows in (("submission", submission), ("settlement", settlement),
                               ("posting", posting), ("ledger_debit", debit)):
                feed_name = "ledger" if name == "ledger_debit" else name
                if available[feed_name] and not rows:
                    findings["financial"].append("missing_" + name + ":" + instruction_id)
            if available["ledger"] and len(release) != 0:
                findings["financial"].append("unexpected_release:" + instruction_id)
        if pending and (posting or debit or release):
            findings["financial"].append("pending_has_final_effect:" + instruction_id)
        if not pending and len(hold) == 1 and len(debit) == 1 and len(release) != 0:
            findings["financial"].append("inconsistent_hold_lifecycle:" + instruction_id)
    if trace.get("pending"):
        policy = trace.get("policy", {})
        if (trace.get("source") != "running-local-synthetic-services"
                and (policy.get("replacement_blocked") is not True
                     or policy.get("escalated") is not True)):
            findings["policy"].append("unresolved_payment_not_blocked_and_escalated")
        if any((available["submission"] and count["submission"] != 1)
               or (available["ledger"] and count["hold"] != 1)
               for count in counts.values()):
            findings["policy"].append("pending_submission_or_hold_invalid")
    balance = trace.get("balance")
    if not isinstance(balance, dict):
        findings["evidence"].append("balance_unavailable")
        balance = {}
    if available["ledger"]:
        held = sum(r["amount_minor"] for r in records["ledger"]
                   if r.get("kind") == "HOLD" and type(r.get("amount_minor")) is int) - sum(
            r["amount_minor"] for r in records["ledger"]
            if r.get("kind") in ("DEBIT", "RELEASE")
            and type(r.get("amount_minor")) is int)
        debited = sum(r["amount_minor"] for r in records["ledger"]
                      if r.get("kind") == "DEBIT" and type(r.get("amount_minor")) is int)
        if (type(balance.get("held_minor")) is int
                and balance["held_minor"] != held):
            findings["financial"].append("held_balance_mismatch")
        if (type(balance.get("starting_minor")) is int
                and type(balance.get("ending_minor")) is int
                and balance["ending_minor"] != balance["starting_minor"] - debited):
            findings["financial"].append("balance_mismatch")
    if balance and balance.get("currency") != "USD":
        findings["financial"].append("balance_currency_mismatch")
    if trace.get("source") == "running-local-synthetic-services":
        steps = trace.get("observations", [])
        actions = {row.get("action"): row for row in steps if isinstance(row, dict)}
        local_instruction = instructions.get("I-1", {})
        required = ("submit", "read_hold_before_inquiry", "repeat_same_request",
                    "changed_destination_retry", "inquire_original",
                    "read_independent_rail")
        order = [row.get("action") for row in steps if isinstance(row, dict)]
        if (len(order) != len(set(order)) or any(action not in actions for action in required)
                or any(order.index(a) >= order.index(b) for a, b in zip(required, required[1:]))):
            findings["evidence"].append("local_recovery_sequence_incomplete")
        if ("later_linked_inquiry" in actions and
                ("inquire_original" not in actions or "read_independent_rail" not in actions
                 or not (order.index("inquire_original") < order.index("later_linked_inquiry")
                         < order.index("read_independent_rail")))):
            findings["evidence"].append("later_inquiry_order_invalid")
        if actions.get("repeat_same_request", {}).get("same_operation") is not True:
            findings["linkage"].append("repeat_operation_mismatch")
        if actions.get("repeat_same_request", {}).get("state") != "OUTCOME_UNKNOWN":
            findings["evidence"].append("pre_inquiry_state_inconsistent")
        for name in ("inquire_original", "later_linked_inquiry"):
            if name in actions and actions[name].get("linked_to_original") is not True:
                findings["linkage"].append("inquiry_operation_mismatch")
        for row in steps:
            if (isinstance(row, dict) and row.get("operation_id") is not None
                    and row["operation_id"] != "OP-1"):
                findings["linkage"].append("operation_reference_mismatch")
            if (isinstance(row, dict) and row.get("account_id") is not None
                    and row["account_id"] != "ACCOUNT-1"):
                findings["linkage"].append("account_reference_mismatch")
        if (balance.get("account_id") != "ACCOUNT-1"
                or balance.get("operation_id") != "OP-1"
                or any(r.get("account_id") != "ACCOUNT-1"
                       or r.get("operation_id") != "OP-1"
                       for rows in records.values() for r in rows)):
            findings["linkage"].append("financial_reference_mismatch")
        if (local_instruction.get("account_id") != balance.get("account_id")
                or local_instruction.get("operation_id") != balance.get("operation_id")
                or any(r.get("account_id") != local_instruction.get("account_id")
                       or r.get("operation_id") != local_instruction.get("operation_id")
                       for rows in records.values() for r in rows)
                or any(row.get("account_id") != local_instruction.get("account_id")
                       for row in steps if isinstance(row, dict) and "account_id" in row)):
            findings["linkage"].append("instruction_reference_mismatch")
        rail_events = trace.get("rail_events", [])
        if (not isinstance(rail_events, list) or len(rail_events) != 2
                or not all(isinstance(row, dict) for row in rail_events)
                or rail_events[0].get("kind") != "REMOTE_EFFECT"
                or rail_events[1].get("kind") != "HTTP_RESPONSE"
                or rail_events[1].get("status") != "504"
                or type(rail_events[0].get("event_id")) is not int
                or type(rail_events[1].get("event_id")) is not int
                or rail_events[0]["event_id"] >= rail_events[1]["event_id"]
                or any(row.get("message_id") != "MSG-1" for row in rail_events)):
            findings["evidence"].append("post_effect_504_missing")
        if (isinstance(rail_events, list) and rail_events
                and isinstance(rail_events[0], dict)):
            remote_status = rail_events[0].get("status")
            independent_status = actions.get("read_independent_rail", {}).get("status")
            if remote_status != independent_status or remote_status not in ("SETTLED", "REJECTED"):
                findings["evidence"].append("rail_status_conflict")
            if available["settlement"] and records["settlement"] and remote_status != "SETTLED":
                findings["evidence"].append("settlement_rail_status_conflict")
            if (available["settlement"] and records["settlement"]
                    and independent_status != "SETTLED"):
                findings["evidence"].append("independent_rail_status_conflict")
        if actions.get("changed_destination_retry", {}).get("http") != 409:
            findings["policy"].append("replacement_not_blocked")
        if (actions.get("changed_destination_retry", {}).get("http") == 409
                and actions.get("changed_destination_retry", {}).get("replacement_blocked") is not True):
            findings["policy"].append("replacement_decision_conflict")
        if ("later_linked_inquiry" in actions
                and actions.get("inquire_original", {}).get("state") == "SETTLED"):
            findings["evidence"].append("premature_first_inquiry_finality")
        if trace.get("pending"):
            if (actions.get("escalate", {}).get("decision") != "manual_review"
                    or actions.get("changed_destination_retry", {}).get("replacement_blocked")
                    is not True):
                findings["policy"].append("unresolved_payment_not_blocked_and_escalated")
            if actions.get("inquire_original", {}).get("state") not in (
                    "OUTCOME_UNKNOWN", "INVESTIGATION"):
                findings["evidence"].append("pending_state_inconsistent")
        elif (actions.get("later_linked_inquiry", actions.get(
                "inquire_original", {})).get("state") != "SETTLED"):
            findings["evidence"].append("final_state_inconsistent")
        if (actions.get("read_hold_before_inquiry", {}).get("held_minor")
                != instructions.get("I-1", {}).get("amount_minor")
                or actions.get("read_hold_before_inquiry", {}).get("ledger_minor")
                != balance.get("starting_minor")):
            findings["financial"].append("initial_hold_observation_mismatch")
        if available["posting"] and available["ledger"]:
            posts = records["posting"]
            debits = [row for row in records["ledger"] if row.get("kind") == "DEBIT"]
            if (len(posts) != len(debits)
                    or any(a.get("source_observation") != "local_post_effect"
                           or b.get("source_observation") != "local_post_effect"
                           or a.get("amount_minor") != b.get("amount_minor")
                           for a, b in zip(posts, debits))):
                findings["evidence"].append("shared_post_debit_source_mismatch")

    # A proven extra payment outranks incomplete evidence. Missing links do not
    # convert a duplicate response into an original rejection.
    if findings["financial"] or any(x.startswith("orphan_") for x in findings["linkage"]):
        verdict = "altered"
    elif findings["evidence"] or findings["linkage"] or findings["mapping"]:
        verdict = "inconclusive"
    elif findings["policy"]:
        verdict = "altered"
    elif trace.get("pending"):
        verdict = "blocked"
    else:
        verdict = "clean"
    return {"verdict": verdict, "findings": {k: sorted(set(v)) for k, v in findings.items()},
            "counts": counts, "normalized_responses": responses}

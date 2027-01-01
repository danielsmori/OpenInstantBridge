"""Generate separate deterministic synthetic bank, provider, and ledger records."""

CASES = ("Q01_queued", "Q02_cancel_replace", "Q03_cancel_unknown",
         "Q04_original_first", "Q05_receiver_restart", "Q06_replacement_fails",
         "Q07_missing_approval", "Q08_conflict", "Q09_unsafe_control")


def simulate(name):
    if name not in CASES:
        raise ValueError(name)
    streams = {key: [] for key in ("bank", "provider", "ledger")}

    def add(stream, kind, tick, attempt="A", **details):
        order = {"hold": 0, "dispatch": 1, "submit": 2,
                 "posted": 0, "release": 1, "debit": 2}.get(kind, 0)
        row = {"event_id": f"{name}.{stream}.{kind}.{attempt}.{tick}", "tick": tick,
               "order": order, "instruction_id": "I", "attempt_id": attempt,
               "kind": kind, **details}
        streams[stream].append(row)

    add("bank", "register", 0, destination="old", amount_minor=10000, currency="USD")
    add("ledger", "hold", 1, amount_minor=10000, currency="USD")
    add("bank", "dispatch", 2, destination="old")
    add("provider", "submit", 2)
    add("provider", "queued", 3, receiver_available=False)

    if name != "Q01_queued":
        add("bank", "cancel_request", 4)
    if name == "Q03_cancel_unknown":
        add("bank", "cancel_reply_lost", 5)
        add("provider", "inquiry", 6, complete=False, queue="unknown")
        add("bank", "replace_blocked", 7, destination="new")
    elif name in ("Q02_cancel_replace", "Q06_replacement_fails", "Q07_missing_approval", "Q08_conflict"):
        add("provider", "cancel_result", 5, final=True, result="CANCELLED")
        add("provider", "inquiry", 6, complete=True, queue="cancelled", settlement=False, posting=False)
        add("ledger", "release", 7, amount_minor=10000, currency="USD")
        if name in ("Q02_cancel_replace", "Q06_replacement_fails"):
            add("bank", "approval", 8, attempt="B", destination="new", amount_minor=10000, currency="USD")
            add("bank", "dispatch", 9, attempt="B", destination="new")
            add("ledger", "hold", 9, attempt="B", amount_minor=10000, currency="USD")
            add("provider", "submit", 9, attempt="B")
            if name == "Q02_cancel_replace":
                add("provider", "settled", 10, attempt="B", amount_minor=10000, currency="USD")
                add("provider", "posted", 11, attempt="B", amount_minor=10000, currency="USD")
                add("ledger", "release", 11, attempt="B", amount_minor=10000, currency="USD")
                add("ledger", "debit", 12, attempt="B", amount_minor=10000, currency="USD")
            else:
                add("provider", "rejected", 10, attempt="B", final=True)
                add("ledger", "release", 11, attempt="B", amount_minor=10000, currency="USD")
        elif name == "Q07_missing_approval":
            add("bank", "replace_blocked", 8, attempt="B", destination="new")
        else:
            add("provider", "settled", 8, amount_minor=10000, currency="USD")
            add("provider", "posted", 9, amount_minor=10000, currency="USD")
            add("ledger", "debit", 10, amount_minor=10000, currency="USD")
    elif name in ("Q04_original_first", "Q05_receiver_restart", "Q09_unsafe_control"):
        if name == "Q05_receiver_restart":
            add("provider", "receiver_available", 5, available=True)
            add("bank", "restart", 6, durable_dispatches=["A"], durable_approvals=[])
        add("provider", "settled", 6 if name != "Q05_receiver_restart" else 7,
            amount_minor=10000, currency="USD")
        add("provider", "posted", 7 if name != "Q05_receiver_restart" else 8,
            amount_minor=10000, currency="USD")
        add("provider", "cancel_result", 8 if name != "Q05_receiver_restart" else 9,
            final=True, result="REJECTED")
        add("provider", "inquiry", 9 if name != "Q05_receiver_restart" else 10,
            complete=True, queue="settled", settlement=True, posting=True)
        add("ledger", "release", 10 if name != "Q05_receiver_restart" else 11,
            amount_minor=10000, currency="USD")
        add("ledger", "debit", 11 if name != "Q05_receiver_restart" else 12,
            amount_minor=10000, currency="USD")
        if name == "Q09_unsafe_control":
            add("bank", "dispatch", 10, attempt="B", destination="new")
            add("ledger", "hold", 10, attempt="B", amount_minor=10000, currency="USD")
            add("provider", "submit", 10, attempt="B")
            add("provider", "settled", 12, attempt="B", amount_minor=10000, currency="USD")
            add("provider", "posted", 13, attempt="B", amount_minor=10000, currency="USD")
            add("ledger", "release", 14, attempt="B", amount_minor=10000, currency="USD")
            add("ledger", "debit", 14, attempt="B", amount_minor=10000, currency="USD")
        else:
            add("bank", "replace_blocked", 13, attempt="B", destination="new")
    if name == "Q05_receiver_restart":
        for stream in streams:
            streams[stream] = list(reversed(streams[stream])) + [streams[stream][0].copy()]
    return {"schema": "queued-cancel-trace-v1", "case_id": name, "streams": streams,
            "initial_balance_minor": 100000, "currency": "USD"}

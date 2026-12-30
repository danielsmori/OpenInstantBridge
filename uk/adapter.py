"""Read a local joined Griffin extract or canonical generic JSON."""
import re

STATES = dict(client={"timeout", "410"}, status={"processing", "returned", "delivered", "accepted"},
              lookup={"processing", "accepted", "delivered", "returned"},
              cash={"credit", "debit"}, ledger={"credit", "debit"},
              scheme={"qualified"}, receiver={"posted"})


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identifier(s):
    return isinstance(s, str) and bool(s.strip())


def positive(x):
    return type(x) is int and x > 0


def normalize(data):
    register = data["instructions"]
    require(register and all(identifier(i) and positive(v) for i, v in register.items()), "register")
    require(positive(data["cutoff"]), "cutoff")
    for feed in ("cash", "ledger"):
        require(type(data["complete"][feed]) is bool, "coverage")
    rows, seen, entries, links = [], {}, {}, {}
    for raw in data["events"]:
        e = raw.copy()
        src = e["source"]
        if "feedItemUid" in e:
            require(src == "cash" and e.pop("status") == "SETTLED", "cleared feed only")
            require(not set(e).intersection({"payment-url", "pence", "entry", "currency", "state"}),
                    "mixed feed formats")
            amount = e.pop("amount")
            direction = e.pop("direction")
            require(direction in ("IN", "OUT"), "feed direction")
            e.update(entry=e.pop("feedItemUid"), pence=amount["minorUnits"],
                     currency=amount["currency"], state="credit" if direction == "IN" else "debit")
        if "payment-url" in e:
            url = e.pop("payment-url")
            require(re.fullmatch(r"/v0/payments/[^/]+", url), "payment-url")
            amount = e.pop("payment-amount")
            require(re.fullmatch(r"[0-9]+\.[0-9]{2}", amount["value"]), "decimal GBP")
            e.update(payment=url.split("/")[-1], scheme=e.pop("unique-scheme-identifier", None),
                     original=e.pop("original-unique-scheme-identifier", None),
                     pence=int(amount["value"].replace(".", "")), currency=amount["currency"],
                     state=e.pop("direction" if src == "cash" else "submission-status"))
            if src == "lookup" and e["state"] == "delivered":
                e["state"] = "accepted"
        require(e["state"] in STATES[src], "unknown state")
        require(e["currency"] == "GBP" and positive(e["pence"]), "GBP pence")
        require(all(type(e[k]) is int for k in ("occurred", "observed")) and
                0 <= e["occurred"] <= e["observed"] <= data["cutoff"], "clock")
        require(identifier(e["event"]) and identifier(e["payment"]), "identity")
        for field in ("scheme", "original", "entry", "attempt", "instruction"):
            require(e.get(field) is None or identifier(e[field]), field)
        require(e["channel"] in ("app", "support"), "channel")
        inbound = src == "cash" and e["state"] == "credit"
        if not inbound:
            require(e["instruction"] in register and identifier(e["attempt"]), "unverified instruction")
            link = (e["instruction"], e["payment"], e["channel"])
            require(links.setdefault(e["attempt"], link) == link, "attempt conflict")
        leg = e.get("refund_leg")
        if leg is not None:
            require(src == "ledger" and e["state"] == "credit" and identifier(leg), "refund leg")
        key = (src, e["event"])
        payload = {k: v for k, v in e.items() if k != "observed"}
        require(seen.setdefault(key, payload) == payload, "event conflict")
        if src in ("cash", "ledger"):
            require(identifier(e["entry"]), "entry")
            effect = tuple(e[k] for k in ("instruction", "payment", "state", "pence", "scheme", "original")) + (leg,)
            require(entries.setdefault((src, e["entry"]), effect) == effect, "entry conflict")
        rows.append(dict(e, raw=raw))
    evidence = data.get("allocation_register", [])
    require(isinstance(evidence, list), "allocation register")
    for link in evidence:
        require(isinstance(link, dict) and identifier(link.get("entry"))
                and identifier(link.get("cash_entry")), "allocation identity")
        require(type(link.get("observed")) is int and 0 <= link["observed"] <= data["cutoff"],
                "allocation clock")
        effect = entries.get(("ledger", link["entry"]))
        require(effect is not None and effect[2] == "credit", "unknown ledger credit")
    return dict(instructions=register, allocation_register=evidence, complete=data["complete"], cutoff=data["cutoff"],
                events=sorted(rows, key=lambda e: e["observed"]))


def unique(rows):
    seen = set()
    for e in rows:
        key = (e["source"], e["entry"] if e["source"] in ("cash", "ledger") else e["event"])
        if key not in seen:
            seen.add(key)
            yield e

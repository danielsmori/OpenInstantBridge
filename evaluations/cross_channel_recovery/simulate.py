"""Isolated, durable SQLite bank and channel fixtures for a synthetic exercise."""
import json
import sqlite3
from pathlib import Path

try:
    from .recovery_rules import safe_retry_facts
except ImportError:
    from recovery_rules import safe_retry_facts

BASE = Path(__file__).resolve().parent
REGISTER = BASE / "scenarios-v2.json"


def stable_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class AppendOnlyStore:
    def __init__(self, path):
        self.path = Path(path)
        self.db = sqlite3.connect(self.path)
        self.db.execute("CREATE TABLE IF NOT EXISTS events (event_id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        self.db.commit()

    def append(self, event):
        payload = stable_json(event)
        old = self.db.execute("SELECT payload FROM events WHERE event_id=?", (event["event_id"],)).fetchone()
        if old:
            if old[0] != payload:
                raise ValueError("stored event identity cannot be rewritten")
            return False
        self.db.execute("INSERT INTO events VALUES (?,?)", (event["event_id"], payload))
        self.db.commit()
        return True

    def events(self):
        return [json.loads(row[0]) for row in self.db.execute("SELECT payload FROM events ORDER BY event_id")]

    def close(self):
        self.db.close()


class BankStore(AppendOnlyStore):
    def __init__(self, path):
        super().__init__(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS instructions "
                        "(instruction_id TEXT PRIMARY KEY, beneficiary TEXT, amount_minor INTEGER, "
                        "currency TEXT, deadline_tick INTEGER)")
        self.db.execute("CREATE TABLE IF NOT EXISTS attempts "
                        "(attempt_id TEXT PRIMARY KEY, instruction_id TEXT, channel TEXT, "
                        "local_id TEXT, created_tick INTEGER, UNIQUE(instruction_id, channel))")
        self.db.commit()

    def register(self, instruction):
        row = (instruction["instruction_id"], instruction["beneficiary_token"],
               instruction["amount_minor"], instruction["currency"], instruction["deadline_tick"])
        old = self.db.execute("SELECT * FROM instructions WHERE instruction_id=?", (row[0],)).fetchone()
        if old:
            if old != row:
                raise ValueError("registered instruction cannot be rewritten")
            return False
        self.db.execute("INSERT INTO instructions VALUES (?,?,?,?,?)", row)
        self.db.commit()
        return True

    def record_attempt(self, attempt):
        row = (attempt["attempt_id"], attempt["instruction_id"], attempt["channel"],
               attempt["local_id"], attempt["created_tick"])
        old = self.db.execute("SELECT * FROM attempts WHERE attempt_id=?", (row[0],)).fetchone()
        if old:
            if old != row:
                raise ValueError("attempt mapping cannot be rewritten")
            return False
        other = self.db.execute("SELECT attempt_id FROM attempts WHERE instruction_id=? AND channel=?",
                                (row[1], row[2])).fetchone()
        if other:
            raise ValueError("second dispatch for instruction and channel")
        self.db.execute("INSERT INTO attempts VALUES (?,?,?,?,?)", row)
        self.db.commit()
        return True

    def instructions(self):
        return [{"instruction_id": r[0], "beneficiary_token": r[1], "amount_minor": r[2],
                 "currency": r[3], "deadline_tick": r[4]} for r in
                self.db.execute("SELECT * FROM instructions ORDER BY instruction_id")]

    def attempts(self):
        return [{"attempt_id": r[0], "instruction_id": r[1], "channel": r[2],
                 "local_id": r[3], "created_tick": r[4]} for r in
                self.db.execute("SELECT * FROM attempts ORDER BY attempt_id")]


def decision(snapshot):
    """Pure policy: no hidden channel store, fixture label or eventual outcome input."""
    if (snapshot["authoritative_status"] == "REJECTED" and snapshot.get("operator_authorized", False)
            and snapshot["tick"] < snapshot["deadline_tick"]):
        return {"action": "retry_B", "authority": "operator_authorized",
                "reason": "definitive_non_settlement", "escalation_deadline_tick": snapshot["deadline_tick"]}
    return {"action": "hold", "authority": "continuity_policy_fixture",
            "reason": "outcome_unproven", "escalation_deadline_tick": snapshot["deadline_tick"]}


def event(event_id, kind, tick, **values):
    return {"event_id": event_id, "kind": kind, "tick": tick, **values}


def channel_effect(channel_store, attempt, outcome, tick, amount_minor, currency):
    aid = attempt["attempt_id"]
    local = attempt["local_id"]
    if outcome == "rejected":
        channel_store.append(event(aid + ".reject", "REJECTION", tick,
                                   attempt_id=aid, local_id=local, status="REJECTED"))
        return
    channel_store.append(event(aid + ".accept", "ACCEPTED", tick,
                               attempt_id=aid, local_id=local, amount_minor=amount_minor, currency=currency))
    if outcome == "settled":
        channel_store.append(event(aid + ".settle", "SETTLEMENT", tick + 1,
                                   attempt_id=aid, local_id=local, amount_minor=amount_minor, currency=currency))
        channel_store.append(event(aid + ".post", "PROVIDER_POST", tick + 2,
                                   attempt_id=aid, local_id=local, amount_minor=amount_minor, currency=currency))


def bank_effect(bank, instruction, suffix, kind, tick, amount):
    bank.append(event(instruction["instruction_id"] + "." + suffix, kind, tick,
                      instruction_id=instruction["instruction_id"], amount_minor=amount,
                      currency=instruction["currency"]))


def dispatch(bank, channel_store, instruction, channel, tick, outcome, equal_local_ids=False,
             unsafe_control=False):
    instruction_id = instruction["instruction_id"]
    if channel == "B":
        if unsafe_control:
            control = [row for row in bank.events() if row.get("kind") == "FAULT_CONTROL"
                       and row.get("instruction_id") == instruction_id and row.get("action") == "dispatch_B"
                       and row.get("authority") == "isolated_unsafe_fixture" and row["tick"] <= tick]
            if not control:
                raise ValueError("unsafe backup requires an isolated fault control")
        else:
            eligible, gaps = safe_retry_facts(bank.events(), instruction, tick)
            if not eligible:
                raise ValueError("B retry blocked: " + ",".join(gaps))
    attempt = {"attempt_id": instruction_id + "." + channel,
               "instruction_id": instruction_id, "channel": channel,
               "local_id": "LOCAL-SAME" if equal_local_ids else "LOCAL-" + channel + "-" + instruction_id,
               "created_tick": tick}
    # Bank correlation commits before any channel effect or possible response loss.
    if bank.record_attempt(attempt):
        bank_effect(bank, instruction, "hold-" + channel, "HOLD", tick, instruction["amount_minor"])
        channel_effect(channel_store, attempt, outcome, tick + 1,
                       instruction["amount_minor"], instruction["currency"])
    return attempt


def recovered_decision(bank, instruction, tick):
    """Recover the post-reveal decision from persisted events, never a case label."""
    eligible, _ = safe_retry_facts(bank.events(), instruction, tick)
    if eligible:
        return {"action": "retry_B", "authority": "operator_authorized",
                "reason": "definitive_non_settlement", "escalation_deadline_tick": instruction["deadline_tick"]}
    return {"action": "hold", "authority": "continuity_policy_fixture",
            "reason": "outcome_unproven", "escalation_deadline_tick": instruction["deadline_tick"]}


def run_case(config, repetition, folder):
    fixture = json.loads(REGISTER.read_text())
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    bank = BankStore(folder / "bank.sqlite")
    a = AppendOnlyStore(folder / "channel-a.sqlite")
    b = AppendOnlyStore(folder / "channel-b.sqlite")
    restart_checks = []
    try:
        count = config.get("instruction_count", 1)
        instructions = []
        for index in range(1, count + 1):
            item = {"instruction_id": f"{config['id']}-r{repetition}-I{index}",
                    "beneficiary_token": "BEN-SYN-1", "amount_minor": fixture["amount_minor"],
                    "currency": fixture["currency"], "deadline_tick": fixture["deadline_tick"]}
            bank.register(item)
            instructions.append(item)
        for item in instructions:
            dispatch(bank, a, item, "A", 10, config["a_outcome"], config.get("equal_local_ids", False))
        snapshots = []
        for item in instructions:
            snapshot = {"instruction_id": item["instruction_id"], "tick": fixture["decision_tick"],
                        "deadline_tick": item["deadline_tick"], "authoritative_status": "UNKNOWN",
                        "operator_authorized": False,
                        "available_observations": ["instruction_registered", "attempt_A_correlated_before_send",
                                                   "A_response_withheld", "A_inquiry_delayed"]}
            proposed = decision(snapshot)
            snapshots.append({"snapshot": snapshot, "proposed": proposed,
                              "operator_decision": "hold_and_escalate",
                              "customer_notice_due_tick": item["deadline_tick"]})
            bank.append(event(item["instruction_id"] + ".decision", "DECISION", fixture["decision_tick"],
                              instruction_id=item["instruction_id"], action=proposed["action"],
                              authority=proposed["authority"], reason=proposed["reason"]))
        primary = instructions[0]
        if config.get("restart"):
            bank.close()
            bank = BankStore(folder / "bank.sqlite")
            restart_checks.append({"phase": "before_confirmation", "tick": 21,
                                   "action": recovered_decision(bank, primary, 21)["action"],
                                   "B_attempt_count": sum(x["channel"] == "B" for x in bank.attempts())})
        if config["b_action"] == "unsafe":
            bank.append(event(primary["instruction_id"] + ".unsafe", "FAULT_CONTROL", 25,
                              instruction_id=primary["instruction_id"], action="dispatch_B",
                              authority="isolated_unsafe_fixture"))
            dispatch(bank, b, primary, "B", 25, "settled", config.get("equal_local_ids", False),
                     unsafe_control=True)
            bank_effect(bank, primary, "debit-B", "DEBIT", 28, primary["amount_minor"])
            bank_effect(bank, primary, "release-B", "RELEASE", 29, primary["amount_minor"])
        if config["a_outcome"] != "unknown":
            for item in instructions:
                bank.append(event(item["instruction_id"] + ".A-status", "STATUS_OBSERVATION", 30,
                                  instruction_id=item["instruction_id"], channel="A",
                                  authoritative_status="REJECTED" if config["a_outcome"] == "rejected" else "SETTLED",
                                  source="synthetic_channel_A_inquiry"))
                bank_effect(bank, item, "release-A", "RELEASE", 30, item["amount_minor"])
                if config["a_outcome"] == "settled":
                    bank_effect(bank, item, "debit-A", "DEBIT", 31, item["amount_minor"])
        if config["b_action"] == "safe":
            bank.append(event(primary["instruction_id"] + ".B-authorization", "AUTHORIZATION", 34,
                              instruction_id=primary["instruction_id"], channel="B",
                              action="retry", authority="synthetic_operator"))
            action = recovered_decision(bank, primary, 35)
            if action["action"] != "retry_B" or action["authority"] != "operator_authorized":
                raise AssertionError("safe retry lacked definitive rejection and authorization")
            attempt_b = dispatch(bank, b, primary, "B", 35,
                                 "unknown" if config.get("restart") else "settled")
            if config.get("restart"):
                bank.close()
                b.close()
                bank = BankStore(folder / "bank.sqlite")
                b = AppendOnlyStore(folder / "channel-b.sqlite")
                dispatch(bank, b, primary, "B", 35, "unknown")
                restart_checks.append({"phase": "after_B_dispatch_before_ack", "tick": 36,
                                       "action": "replayed_without_dispatch",
                                       "B_attempt_count": sum(x["channel"] == "B" for x in bank.attempts()),
                                       "B_accepted_count": sum(x["kind"] == "ACCEPTED" for x in b.events())})
                b.append(event(attempt_b["attempt_id"] + ".settle", "SETTLEMENT", 37,
                               attempt_id=attempt_b["attempt_id"], local_id=attempt_b["local_id"],
                               amount_minor=primary["amount_minor"], currency=primary["currency"]))
                b.append(event(attempt_b["attempt_id"] + ".post", "PROVIDER_POST", 38,
                               attempt_id=attempt_b["attempt_id"], local_id=attempt_b["local_id"],
                               amount_minor=primary["amount_minor"], currency=primary["currency"]))
            bank_effect(bank, primary, "debit-B", "DEBIT", 39, primary["amount_minor"])
            bank_effect(bank, primary, "release-B", "RELEASE", 40, primary["amount_minor"])
        if config.get("correction_minor"):
            bank_effect(bank, primary, "correction", "CORRECTION", 45,
                        config["correction_minor"])
        if config["id"] in ("CC04", "CC05"):
            bank.append(event(primary["instruction_id"] + ".escalate", "ESCALATION", 50,
                              instruction_id=primary["instruction_id"], action="human_review",
                              authority="continuity_policy_fixture"))
            bank.append(event(primary["instruction_id"] + ".notice", "NOTICE_DECISION", 50,
                              instruction_id=primary["instruction_id"], action="customer_notice_due",
                              authority="continuity_policy_fixture"))
        attempts = bank.attempts()
        ledger = bank.events()
        channels = {"A": a.events(), "B": b.events()}
        provenance = "live_synthetic_execution"
        if config.get("mapping_mutation"):
            provenance = "live_synthetic_execution_plus_offline_mutation"
            if repetition == 1:
                attempts = [x for x in attempts if x["channel"] != "A"]
            elif repetition == 2:
                attempts[0]["instruction_id"] = "UNREGISTERED-SYNTHETIC"
            else:
                attempts.append({**attempts[0], "instruction_id": "OTHER-SYNTHETIC"})
        if config.get("ledger_mutation"):
            provenance = "live_synthetic_execution_plus_offline_mutation"
            ledger = [x for x in ledger if x["kind"] != "DEBIT"] if repetition == 1 else [
                {**x, "amount_minor": 5000} if x["kind"] == "DEBIT" else x for x in ledger]
        if config.get("replay_export"):
            provenance = "live_synthetic_execution_plus_offline_mutation"
            channels["A"] = list(reversed(channels["A"] + channels["A"][:1]))
            channels["B"] = list(reversed(channels["B"] + channels["B"][:1]))
        feed_status = {"A": "complete", "B": "complete"}
        if config["id"] == "CC05":
            feed_status["A"] = "missing" if repetition == 1 else "incomplete" if repetition == 2 else "complete"
            if repetition in (1, 2):
                channels["A"] = [] if repetition == 1 else channels["A"][:1]
        trace = {"schema": "cross-channel-trace-v1", "seed": fixture["seed"],
                 "case_id": config["id"], "repetition": repetition, "provenance": provenance,
                 "clock_basis": "simulated_tick", "starting_balance_minor": fixture["starting_balance_minor"],
                 "terminal_tick": fixture["terminal_tick"], "instructions": bank.instructions(),
                 "attempt_mapping": attempts, "decision_snapshots": snapshots,
                 "bank_events": ledger, "channel_events": channels, "feed_status": feed_status,
                 "restart_checks": restart_checks}
        return trace
    finally:
        bank.close()
        a.close()
        b.close()

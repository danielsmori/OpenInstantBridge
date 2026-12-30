"""Read-only adapters for invented legacy and PIPA-shaped response examples.

These map only public field names. They do not implement a provider connector.
"""
from copy import deepcopy


def _identifier(value, field):
    if value is None:
        return None
    if type(value) is not str or not value:
        raise ValueError(f"{field} must be a nonempty string")
    return value


def normalize(observation):
    profile = observation["profile"]
    raw = observation["raw"]
    if not isinstance(raw, dict):
        raise ValueError("response_body_not_an_object")
    if profile == "legacy":
        transfer = raw.get("CreditTransfer", {})
        provider = transfer.get("Id")
        status = transfer.get("Status")
        original = transfer.get("OriginalTransactionDetails", {}).get("Id")
        errors = [] if "Error" not in raw else [raw["Error"].get("Code")]
    elif profile == "pipa":
        provider = raw.get("PmtHubTrakId")
        status = raw.get("Status")
        original = raw.get("OriginalTransactionDetails", {}).get("PmtHubTrakId")
        errors = [row.get("Code") for row in raw.get("Details", [])]
    else:
        raise ValueError(f"unsupported response profile: {profile}")
    if any(type(code) is not str or not code for code in errors):
        raise ValueError("error details must contain nonempty Code strings")
    if observation["response_kind"] not in ("accepted", "duplicate_error"):
        raise ValueError("response_kind_invalid")
    if (observation["response_kind"] == "accepted"
            and (type(provider) is not str or not provider)):
        raise ValueError("accepted_provider_tracking_id_missing")
    if (observation["response_kind"] == "accepted"
            and (type(status) is not str or not status)):
        raise ValueError("accepted_status_missing")
    if type(observation["http_status"]) is not int:
        raise ValueError("http_status_invalid")
    if type(observation["observed_at"]) is not str or not observation["observed_at"]:
        raise ValueError("observation_time_missing")
    return {
        "source_profile": profile,
        "instruction_id": _identifier(observation["instruction_id"], "instruction_id"),
        "attempt_id": _identifier(observation["attempt_id"], "attempt_id"),
        "client_request_id": _identifier(observation["client_request_id"], "client_request_id"),
        "observed_at": observation["observed_at"],
        "response_kind": observation["response_kind"],
        "http_status": observation["http_status"],
        "provider_tracking_id": _identifier(provider, "provider_tracking_id"),
        "original_provider_tracking_id": _identifier(original, "original_provider_tracking_id"),
        "status": status,
        "error_codes": errors,
        "raw": deepcopy(raw),
    }


def make_raw(profile, provider=None, status=None, original=None, errors=()):
    """Construct versioned synthetic examples using documented field names."""
    if profile == "legacy":
        transfer = {}
        if provider is not None:
            transfer["Id"] = provider
        if status is not None:
            transfer["Status"] = status
        if original is not None:
            transfer["OriginalTransactionDetails"] = {"Id": original}
        raw = {"CreditTransfer": transfer}
        if errors:
            raw["Error"] = {"Code": errors[0]}
        return raw
    if profile == "pipa":
        raw = {}
        if provider is not None:
            raw["PmtHubTrakId"] = provider
        if status is not None:
            raw["Status"] = status
        if original is not None:
            raw["OriginalTransactionDetails"] = {"PmtHubTrakId": original}
        if errors:
            raw["Details"] = [{"Code": code} for code in errors]
        return raw
    raise ValueError(f"unsupported response profile: {profile}")

"""Source-neutral supplemental checks, counted as shared custom code for both arms."""


def supplement(rows):
    result = {}
    for row in rows:
        result[row["case"]] = {
            "duplicate_settlement": ("undetermined" if row["settlement"] is None else
                                     "issue" if row["settlement"] > 1 else "clean"),
            "reference": ("unavailable" if not row["references"] else
                          "ambiguous" if len(set(row["references"])) != 1 else "linked"),
            "response": "lost" if row["response_lost"] else "observed",
            "offsetting_credit_minor": row["offsetting_credit_minor"],
        }
    return result

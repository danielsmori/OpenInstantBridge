"""Render the versioned incident JSON as a US Letter PDF (optional reportlab 4.4.5)."""
import argparse
from html import escape
from pathlib import Path

from model import read_json


def render(data, path):
    if data.get("schema") != "incident-recovery-report-v1":
        raise ValueError("expected incident-recovery-report-v1")
    try:
        from reportlab import rl_config
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
    except ImportError as exc:
        raise SystemExit("PDF rendering requires reportlab==4.4.5; JSON generation uses only Python stdlib") from exc
    rl_config.invariant = 1  # fixed PDF metadata IDs/dates for reproducible bytes

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="SmallCell", parent=styles["Normal"], fontSize=7,
                              leading=9, spaceAfter=0))
    styles.add(ParagraphStyle(name="TinyCell", parent=styles["Normal"], fontSize=6,
                              leading=8, spaceAfter=0))
    styles.add(ParagraphStyle(name="Title2", parent=styles["Title"], fontSize=18,
                              leading=21, alignment=TA_CENTER, spaceAfter=9))
    styles["Normal"].fontSize = 9
    styles["Normal"].leading = 12
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(path), pagesize=letter, rightMargin=.55*inch,
                            leftMargin=.55*inch, topMargin=.58*inch,
                            bottomMargin=.55*inch, title="OpenInstantBridge synthetic recovery evaluation",
                            author="OpenInstantBridge evaluation toolkit")
    story = []
    p = lambda value, style="Normal": Paragraph(escape(str(value)), styles[style])
    def section(title, body):
        story.append(Paragraph(escape(title), styles["Heading2"]))
        story.append(p(body))
        story.append(Spacer(1, 7))
    def table(rows, widths, tiny=False):
        style = "TinyCell" if tiny else "SmallCell"
        cells = [[p(value, style) for value in row] for row in rows]
        result = Table(cells, colWidths=widths, repeatRows=1, hAlign="LEFT")
        result.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#e7edf4")),
            ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0,0), (-1,-1), .25, colors.HexColor("#d0d8e0")),
            ("VALIGN", (0,0), (-1,-1), "TOP"),
            ("LEFTPADDING", (0,0), (-1,-1), 3), ("RIGHTPADDING", (0,0), (-1,-1), 3),
            ("TOPPADDING", (0,0), (-1,-1), 3), ("BOTTOMPADDING", (0,0), (-1,-1), 3),
        ]))
        story.append(result)
        story.append(Spacer(1, 8))

    story.append(Paragraph("OpenInstantBridge: Overnight Recovery", styles["Title2"]))
    story.append(p("Synthetic project evaluation | Report schema: " + data["schema"] +
                   " | Source revision: " + data["source_revision"], "SmallCell"))
    story.append(Spacer(1, 10))
    section("Finding", data["summary"])
    section("Scope and severity", data["scope"] + ". " + data["severity"]["rationale"])
    table([["Measure", "Original", "Corrected"],
           ["Expected routing", "36/36", "36/36"],
           ["Terminal balance agreement", "30/36", "36/36"],
           ["Terminal +USD 300 difference", "6/36", "0/36"],
           ["Native alert quality", "Undetermined", "Undetermined"]],
          [2.4*inch, 2.05*inch, 2.05*inch])
    section("Expected and actual financial effect", data["expected_financial_effect"] +
            " Actual: six original cases had bridge minus synthetic core = +USD 300. "
            "The corrected cases agree at the named terminal observation.")
    story.append(Paragraph("Observed timeline: capped-offline_unknown-1", styles["Heading2"]))
    table([["Recorded step", "Bridge (USD)", "Core (USD)"]] +
          [[step["sequence"], "Unavailable" if step["bridge_available_minor"] is None else
            f"{step['bridge_available_minor']/100:,.2f}",
            "Unavailable" if step["core_available_minor"] is None else
            f"{step['core_available_minor']/100:,.2f}"] for step in data["timeline"]],
          [3.0*inch, 1.75*inch, 1.75*inch])
    section("Alerts and evidence gaps", data["alert_quality"]["status"] +
            ". Missing alert feeds are excluded from TP/FN/FP/TN; a complete empty feed would be scored.")
    section("Cause and correction", data["cause"]["text"] + " " + data["corrective_action"]["text"])
    section("Responsibility", data["responsible_party"])
    section("Unresolved questions", " ".join(data["unresolved_questions"]))
    section("Limits", " ".join(data["limitations"]))
    story.append(Paragraph("Appendix: 36 paired synthetic runs", styles["Heading2"]))
    story.append(p("Amounts are integer minor units in JSON. Difference = bridge minus core. "
                   "Each case points to a preserved raw trace in the JSON report.", "SmallCell"))
    story.append(Spacer(1, 5))
    rows = [["Case ID", "Routing B/A", "Before B/C/diff (USD)", "After B/C/diff (USD)"]]
    for run in data["paired_runs"]:
        def values(item):
            return " / ".join("?" if item[key] is None else f"{item[key]/100:+.2f}"
                              for key in ("bridge_minor", "core_minor", "bridge_minus_core_minor"))
        rows.append([run["case_id"], run["routing_before"] + "/" + run["routing_after"],
                     values(run["before"]), values(run["after"])])
    table(rows, [2.08*inch, 1.0*inch, 1.71*inch, 1.71*inch], tiny=True)
    base = "https://github.com/danielsmori/OpenInstantBridge/"
    story.append(Paragraph("Source references", styles["Heading2"]))
    for ref in data["generated_from"]:
        url = base + ("tree/" if ref.endswith("/") else "blob/") + data["source_revision"] + "/" + ref
        story.append(Paragraph(f'<link href="{escape(url, quote=True)}">{escape(ref)}</link>',
                               styles["SmallCell"]))
    def footer(canvas, document):
        canvas.setFont("Helvetica", 8)
        canvas.drawString(.55*inch, .35*inch, "Synthetic evaluation; no live core or rail claim")
        canvas.drawRightString(7.95*inch, .35*inch, str(document.page))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def render_generic(data, path):
    """Print a compact report for any normalized provider-evaluation-v1 input."""
    if data.get("schema") != "provider-incident-report-v1":
        raise ValueError("expected provider-incident-report-v1")
    try:
        from reportlab import rl_config
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    except ImportError as exc:
        raise SystemExit("PDF rendering requires reportlab==4.4.5") from exc
    rl_config.invariant = 1
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(path), pagesize=letter, leftMargin=.55*inch,
                            rightMargin=.55*inch, topMargin=.58*inch,
                            bottomMargin=.55*inch, title="Portable provider evaluation",
                            author="OpenInstantBridge evaluation toolkit")
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="TinyReport", parent=styles["Normal"], fontSize=7, leading=9))
    para = lambda value, style="Normal": Paragraph(escape(str(value)), styles[style])
    story = [para("Provider incident and recovery evaluation", "Title"),
             para(data["summary"]), Spacer(1, 8), para("Scope", "Heading2"),
             para(data["scope"]), para("Dataset: " + data["dataset_id"] +
                  " | Revision: " + data["source_revision"], "TinyReport")]
    for title, value in (("Severity", data["severity"]["value"] + ": " + data["severity"]["rationale"]),
                         ("Expected financial effect", data["expected_financial_effect"]),
                         ("Actual financial effect", data["actual_financial_effect"]),
                         ("Cause", data["cause"]["text"]),
                         ("Responsible party", data["responsible_party"]),
                         ("Corrective action", data["corrective_action"]["text"]),
                         ("Repeat test", data["repeat_test"]),
                         ("Unresolved questions", " ".join(data["unresolved_questions"])),
                         ("Limits", " ".join(data["limitations"]))):
        story.extend((para(title, "Heading2"), para(value)))
    metrics = data["alert_quality"]["all"]
    story.extend((para("Alert quality", "Heading2"),
                  para("TP={TP}, FN={FN}, FP={FP}, TN={TN}, excluded={excluded}; "
                       "recall={recall}, precision={precision}, false-positive rate={false_positive_rate}".format(
                           **{key: metrics[key] for key in ("TP", "FN", "FP", "TN", "excluded")},
                           recall=metrics["recall"]["display"],
                           precision=metrics["precision"]["display"],
                           false_positive_rate=metrics["false_positive_rate"]["display"]))))
    rows = [["Case", "Outcome / recovery", "Bridge", "Core", "Diff / CCY", "Evidence"]]
    for case in data["cases"]:
        effect = case["financial_effect"]
        rows.append([case["case_id"], case["transaction_outcome"] + " / " + case["recovery"],
                     str(effect["bridge_minor"]) if effect["bridge_minor"] is not None else "unavailable",
                     str(effect["core_minor"]) if effect["core_minor"] is not None else "unavailable",
                     (str(effect["bridge_minus_core_minor"]) + " " + case["currency"])
                     if effect["bridge_minus_core_minor"] is not None else "unavailable",
                     effect["verdict"]])
    story.append(para("Case results (integer minor units)", "Heading2"))
    widths = [1.25*inch, 1.65*inch, .78*inch, .78*inch, .95*inch, 1.09*inch]
    table = Table([[para(value, "TinyReport") for value in row] for row in rows],
                  colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#e7edf4")),
                               ("GRID", (0,0), (-1,-1), .25, colors.HexColor("#d0d8e0")),
                               ("VALIGN", (0,0), (-1,-1), "TOP")]))
    story.append(table)
    story.append(para("Alert scoring and observation timeline", "Heading2"))
    for case in data["cases"]:
        story.append(para(case["case_id"], "Heading3"))
        for unit in case["assessment_units"]:
            story.append(para(f"{unit['check']} ({unit['operation']}): {unit['observed']}; "
                              f"alert {unit['classification']}; feed {unit['feed_status']}; "
                              f"missing {', '.join(unit['missing']) or 'none'}", "TinyReport"))
        for event in case["timeline"]:
            detail = ", ".join(f"{key}={event[key]}" for key in ("amount_minor", "count", "state")
                               if key in event)
            story.append(para(f"{event['phase']} / {event['source']} / {event['event_type']} "
                              f"/ {event['operation']}: {detail or 'no value'} "
                              f"[source: {event['source_ref']}]", "TinyReport"))
    def footer(canvas, document):
        canvas.setFont("Helvetica", 8)
        canvas.drawString(.55*inch, .35*inch, "Offline record analysis; verify source and access limits")
        canvas.drawRightString(7.95*inch, .35*inch, str(document.page))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_json")
    parser.add_argument("output_pdf")
    args = parser.parse_args()
    render(read_json(args.input_json), args.output_pdf)

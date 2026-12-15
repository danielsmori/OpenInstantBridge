# Offline provider evaluation kit v1.1.1

This kit is a local analysis tool for sanitized synthetic test records. It needs Python 3.10+ and no credentials, Docker, Java, network access or running middleware. The project and mock exports are both project-generated; they do not demonstrate a provider integration. Core and rail in the overnight experiment are synthetic.

From an extracted archive, run:

```sh
python3 evaluations/provider_toolkit/example.py
```

The command verifies the archive file manifest, re-scores the 36 preserved original and 36 corrected overnight runs, scores the separate synthetic alert control, and compares a project trace mapping with a differently shaped mock provider export. It writes JSON files to `results/`. Printable US Letter reports, their JSON sources and sanitized smoke diagnostics are in `reports/`. The original raw traces and fixture expectations are under `evaluations/overnight-core-recovery/`; no original file is modified. `SHA256SUMS.json` covers every source, sample and report file in the archive. The ZIP checksum is recorded beside the repository copy.

To score your own sanitized records, produce three JSON files: observations, declared expectations and an independent alert feed. See `schema/`, `FIELD-DICTIONARY.md`, `ALERTS.md` and `samples/`. Use `import_generic.py` with a simple column mapping for a generic flat export. It rejects extra fields, including customer and credential fields; do not place private data in the ZIP or published reports. The source must already be sanitized and pseudonymous. The importer never makes network calls or executes a payload.

```sh
python3 evaluations/provider_toolkit/import_generic.py samples/mock-provider-export.json samples/mock-provider-mapping.json /tmp/imported.json
python3 evaluations/provider_toolkit/run.py /tmp/imported.json samples/sample-expectations.json samples/sample-alerts.json /tmp/result.json
```

The mapping file changes column names only. The scoring rules are unchanged. The sample partial export omits a core terminal balance: posting and rail observations remain assessable, while final balance is undetermined. A missing alert feed is also undetermined; it is never assumed to mean zero alerts.

The historical expected routing and balance results are independently checked by `overnight-core-recovery/evaluate.py`: original 36 expected routing, 30 agreements and six +USD 300 differences; corrected 36 expected routing and 36 agreements. The offline scorer adds separate assessment units and explicitly excludes historical alert quality because no complete native alert feed was captured. The six-case synthetic control tests the scorer and must not be presented as middleware alert performance.

To regenerate the machine-readable report from the preserved traces without third-party packages:

```sh
python3 evaluations/provider_toolkit/report.py /tmp/overnight-incident.json
```

To render a PDF locally, install the optional `reportlab==4.4.5` dependency and run `python3 evaluations/provider_toolkit/report_pdf.py /tmp/overnight-incident.json /tmp/overnight-incident.pdf`. The archived PDF works offline without installing it. ReportLab's invariant PDF mode fixes metadata IDs/dates, so repeated renders with the same library version are byte-identical.

For a new sanitized export, use the same observations, expectations and alert files to generate a general incident/recovery report:

```sh
python3 evaluations/provider_toolkit/report_generic.py /tmp/imported.json samples/sample-expectations.json samples/sample-alerts.json /tmp/provider-incident.json
```

Add `--pdf /tmp/provider-incident.pdf` with the optional renderer installed. The JSON and PDF retain per-case outcomes, signed terminal differences, alert classifications, evidence gaps, source references and timelines. Cause, institutional severity, responsible party and closure proof remain unavailable until separately established. `reports/` includes completed project and partial examples in both formats.

See `QUESTIONNAIRE.md` for record requests, access limits and responsibility questions. Final balance agreement requires a final outcome reflected in the core balance. It does not establish whether a bank can authorize spending while a core is unavailable. Cross-channel funds control is outside this evidence.

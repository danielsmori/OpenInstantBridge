# Five-minute offline review · UK lab 1.4.1

Use a local copy of this branch or the extracted versioned package. Keep the parent directories intact. Use Python 3.10–3.15. No installation, accounts, environment secrets or payment services are required. Use only fictional records. Commands below use a POSIX shell.

## 1 · Check the example

From the top of the checkout or unzipped package run

```sh
cd uk
python3 -B -m unittest
python3 -B fps.py benchmark | diff -u report.json -
python3 -B trials.py | diff -u trials.json -
```

No diff means both reports reproduced. Browser automation skips unless UK_CHROME points to an installed Chromium executable. To run it manually, open demo.html locally, select UK16 and move the clock from second 11 to 20. The file embeds evaluator snapshots. No web server is involved.

## 2 · Challenge the allocation

```sh
python3 -B fps.py simulate 16 --starling | python3 -B fps.py check /dev/stdin
```

Inspect the last timeline frame under detail → i1 → legs. The £100 debit is restored in aggregate. A £40 cash leg receives £30 and a £60 leg receives £70. Expect allocation_mismatch, x4 error −1000p, x6 error +1000p and customer_delta 0. Compare UK17 (valid split), UK18 (unverified candidate) and UK21 (ambiguous). Try UK22 for a duplicate debit alongside unidentified cash. [Event diagrams](ARCHITECTURE.md) show the joins. The [study](STUDY.md) compares 40 unresolved swaps with the same cases replayed using independently recorded links. See [posting register](README.md#optional-posting-register) to try adding evidence.

## 3 · Run a blind case

Record the repository commit with `git rev-parse HEAD` or save the package checksum. Before consulting the published cases, have a separate author invent a new sequence and freeze its intended effects, first signal and expected labels. Keep that answer file away from the evaluator. Use the [input contract](README.md#input-contract) for a hand-authored case.json. Assign fresh instruction, posting and event IDs. Include null for unavailable original references. Keep customer postings distinct from cash.

```sh
python3 -B fps.py check case.json > observed.json
# Reveal the author's separate answer only after preserving observed.json
python3 -B fps.py check case.json --truth expected.json > scored.json
```

The answer shape is `[first_signal, {"instruction_id":["verdict", debit_error, credit_error]}]`. Use integers in pence, null for unknown errors and optionally a fourth item mapping leg IDs to signed differences. Check both uk.match and uk.amounts_match, inspect all findings, and record disagreements even when the gross amounts agree. Label self-authored tests as such.

## 4 · Share a result if you choose

Use the [independent evaluation form](https://github.com/danielsmori/OpenInstantBridge/issues/new?template=independent-evaluation.yml) when available on the default branch. Until then copy the [questions](../.github/ISSUE_TEMPLATE/independent-evaluation.yml) into a local note or a public issue if appropriate. Include version, Python, original scenario, expectations, observations, limits and what changed, if anything. Public submissions are optional. Do not supply customer, employer, account, credential or production information. The lab sends nothing.

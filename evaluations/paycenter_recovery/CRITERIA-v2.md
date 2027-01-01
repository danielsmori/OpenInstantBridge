# Additive audit criteria v2

The original PROTOCOL.md, fixtures/v1/cases.json and evidence/v1 remain historical.
This amendment was frozen after seven independent v1 false passes were reproduced,
before correcting the scorer.

1. Every accepted observation must map a provider tracking ID and status from
   the profile's documented fields. Replays for the same attempt and client
   request must preserve the original provider identity, status and HTTP
   response. Profile parity compares normalized identity and status semantics,
   excluding deliberately different error-array representation and raw shape.
2. An unavailable, null, missing or malformed feed is incomplete evidence;
   it cannot imply zero effects. Proven extra settlements from another
   available feed remain visible. Each inconclusive and altered control must
   have its expected finding code.
3. The local service trace must preserve observed effect amounts and account
   and operation links under stable pseudonyms. It may derive no ledger amount
   from a generic hardcoded expected value. The same local POST effect becomes
   both the posting and debit in this evaluation; those two rows are not
   independent corroboration or a bank statement.
4. Before final inquiry, the local hold is the actual held amount and booked
   balance remains at its initial value. An unresolved inquiry retains that
   hold. Final settlement must leave no hold, one observed POST, one debit,
   and a booked balance reduced by the observed debit.
5. The same-request replay must return the same operation. Every inquiry,
   including a later successful one, must link to that operation. The local
   changed-destination request must remain blocked.
6. The independent rail event stream must show REMOTE_EFFECT followed by
   HTTP_RESPONSE with status 504 and ascending event IDs before any inquiry.
   A derived boolean or test label cannot replace that evidence.
7. Local replacement blocking and escalation policy results are derived from
   ordered observations. The escalation row is an evaluation decision, not an
   application customer notice.

Every seven-mutation replay must fail offline for its specific criterion. The
unchanged traces must match their predeclared verdicts and reason codes. This
version remains synthetic, offline and local-only.

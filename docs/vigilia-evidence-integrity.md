# Vigilia report evidence integrity

`run.json` records run, source, executor, and Docker provenance. The companion
`ci/evidence.py` tool **seals a finalized report** by hashing every regular file
in the reporting directory. This is post-processing: do not modify the report
or create more evidence files after sealing.

```sh
python3 ci/validate-run-metadata.py report_workflow-automation-engine/run.json
python3 ci/evidence.py seal report_workflow-automation-engine
python3 ci/evidence.py verify report_workflow-automation-engine
```

`evidence-manifest.json` uses schema v1 with the run ID, SHA-256 algorithm, and
an ordered inventory of relative paths, hashes, and byte lengths. The file is
serialized as canonical UTF-8 JSON with a trailing newline. The inventory
covers `run.json`, `results.jsonl`, native reports, JUnit XML where present,
`linear_log.txt`, failure evidence, and optional `successes/` evidence. It
rejects symlinks, special files, and traversal paths. Verification rejects
changed content, missing entries, **and newly added files**. The three fixed
root-level evidence envelope filenames (`evidence-manifest.json`,
`evidence-manifest.sig`, `evidence-signature.json`) are excluded to avoid
self-referential hashes.

The manifest is generated only when run metadata is finalized and independently
validated against `results.jsonl`. It may seal a correctly finalized *failed*
test run: evidence validity is distinct from a passing quality gate.

`ci/test.sh` seals and verifies the report after normal reporting validation.
The report-level seal does **not** cover the enclosing `ci-results/run.*/`
bootstrap logs and environment file; those will require an outer CI evidence
manifest. Archives containing the report should be verified after extraction.

## Limits

SHA-256 inventory verification detects changes *relative to the supplied
manifest*. Someone who can rewrite the report can also recompute an unsigned
manifest. It is not proof of authenticity, authorization, or trusted execution.
In addition, hashes do not independently attest to container or host integrity.
The sealing tool does not prevent concurrent writers; reports must be quiescent.

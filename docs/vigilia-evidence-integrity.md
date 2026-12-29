# `vigilia` report evidence integrity

`run.json` records run, source, executor, and Docker provenance. The companion
`vigilia-evidence` tool **seals a finalized report** by hashing every regular file
in the reporting directory. This is post-processing: do not modify the report
or create more evidence files after sealing.

```sh
vigilia-validate-run-metadata report_workflow-automation-engine/run.json
vigilia-evidence seal report_workflow-automation-engine
vigilia-evidence verify report_workflow-automation-engine
```

The installed companions run independently of the test executor, from any
project or reporting directory. From a source checkout use `bin/vigilia-evidence`
and `bin/vigilia-validate-run-metadata`. The previous `ci/*.py` entry points
remain compatible. See [independent report tools](vigilia-report-tools.md).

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

A native report seal covers files **inside** that reporting directory; the
persistent sibling `.vigilia.lock` is outside it. In a retained parameter sweep,
those sibling files may be inside the aggregate `inspection/` and `runs/`
inventory. The sweep validator permits only empty regular, non-symlink lock
sidecars named for attempted points. They remain part of the aggregate hash
inventory; unknown or nonempty sidecars are rejected. Older retained sweeps
without lock files remain valid. See the [publication reference](reference/vigilia-publication.md).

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
For reports with processing provenance, sealing and verification also invoke
`vigilia-validate-processing`. This checks recorded input/output hashes,
processing indexes and native assertion links before accepting the report's
complete SHA-256 inventory. A valid failed comparison can be sealed; a
corrupt or incomplete processing record is refused. Historical reports with
no processing provenance remain supported. Use `--require-snapshots` on the
standalone processing validator if external digest-only inputs are unacceptable.
See the [processing contract](../CONVERSIONS.md#processing-provenance-and-retention-d6).

The sealing tool does not prevent concurrent writers; reports must be quiescent.

## Optional Ed25519 detached digital signatures

Signing is a **separate and explicit step** after successful sealing. The
private signing key must be held outside the source checkout, evidence report,
and published CI archives. Do not put an unattended private key into untrusted
pull-request jobs. Use an isolated, trusted signing process or protected runner.

Example key setup (performed once, in a protected location, not in this repo):

```sh
umask 077
mkdir -p "$HOME/.config/vigilia/signing"
openssl genpkey -algorithm ED25519 \
  -out "$HOME/.config/vigilia/signing/assurance-private.pem"
openssl pkey -in "$HOME/.config/vigilia/signing/assurance-private.pem" \
  -pubout -out "$HOME/.config/vigilia/signing/assurance-public.pem"
```

Sign a completed sealed report:

```sh
vigilia-evidence sign report_workflow-automation-engine \
  --private-key "$HOME/.config/vigilia/signing/assurance-private.pem" \
  --public-key "$HOME/.config/vigilia/signing/assurance-public.pem"
```

Verify it with a separately provisioned **trusted** public key:

```sh
vigilia-evidence verify report_workflow-automation-engine \
  --public-key /trusted/location/assurance-public.pem \
  --require-signature
```

This produces `evidence-manifest.sig` (binary, detached Ed25519 signature) and
`evidence-signature.json` (algorithm, signed filename, signature filename, and
SHA-256 fingerprint of the public SubjectPublicKeyInfo DER encoding). Ed25519
is implemented using the system `openssl` CLI; OpenSSL with Ed25519 support is
required for signing and signature verification, but **not** to verify the
unsigned integrity inventory.

The verifier always rechecks the full evidence inventory before authenticating
the manifest. Signature verification fails on an incorrect public key, changed
manifest, changed evidence files, or a missing signature. Replacing both the
manifest and signature with an attacker-owned key will fail against the
independently trusted public key. Merely providing the public key found beside
an archive, without authenticating it through another channel, does **not**
establish the signer's identity. Key custody, rotation, revocation, compromise
response, and trustworthy timestamps remain external policy requirements.

`ci/test.sh` automatically **seals and checks the unsigned report**, but
never signs it or handles private keys. An authorized signing step can run
after the artifact is finalized, independently of the test executor.

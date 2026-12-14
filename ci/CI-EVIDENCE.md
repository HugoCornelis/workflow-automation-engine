# Complete CI artifact integrity and signatures

The existing `ci/evidence.py` protects a **single `vigilia` report directory**.
The outer tool, `ci/ci-artifact-evidence.py`, protects the **complete archived
`ci-results/` directory** after all stages and diagnostic collectors finish.
It includes `run.*/report/`, `environment.txt`, `*.log`, `*.exit-code.txt`,
Automake logs, dependency/bootstrap logs, negative-probe evidence, and serial
Docker-suite reports. A run that failed may still be sealed; the recorded exit
codes are evidence, not proof of success.

## Local workflow

Use a dedicated `CI_RESULTS_DIR` for each CI job. Once **all** results and
post-execution diagnostics have been written, seal and verify the whole tree:

```sh
python3 ci/ci-artifact-evidence.py seal ci-results
python3 ci/ci-artifact-evidence.py verify ci-results
```

The seal writes `ci-artifact-context.json` (a fixed, secret-free allowlist of
provider, job, Git commit and platform attributes) and
`ci-evidence-manifest.json` (canonical versioned SHA-256 inventory). The
inventory covers the complete tree **except** its own three top-level envelope
files: the outer manifest, detached signature and signature descriptor.
It refuses symlinks, special files and changes made during sealing. The
verifier rejects any subsequent addition, removal or modification of files.

Sealing is deliberately *not* performed inside `ci/test.sh`: other hosted job
steps can still append `deps.log`, Docker diagnostics and negative-probe logs
outside individual `run.*` directories. GitHub seals in its final step before
`upload-artifact`; GitLab seals at the end of its script's EXIT handler, after
Docker diagnostics. Their artifact upload path remains `ci-results/`.

A failure **before** the sealing code or its Python interpreter is available can
leave a partial, unsigned/unsealed artifact. Its absence is detectable with the
strict verification option below; it must not be presented as complete
assurance evidence.

## Signatures and trust

Sign a completed outer manifest with a private Ed25519 key held outside the
working tree and artifact. **Do not generate or store a production signing
key in an untrusted CI job**:

```sh
python3 ci/ci-artifact-evidence.py sign ci-results \
  --private-key /secure/assurance-private.pem \
  --public-key /secure/assurance-public.pem
python3 ci/ci-artifact-evidence.py verify ci-results \
  --public-key /trusted/assurance-public.pem --require-signature
```

Signature envelope files are `ci-evidence-manifest.sig` and
`ci-evidence-signature.json`. The public key supplied by the verifier must
come from an **independent trust channel**. The fingerprint stored *inside*
the artifact is only an identifier, not a trust anchor.

## Verify an archive without extracting it

GitHub archives commonly contain the contents of `ci-results/` at their root;
GitLab archives can include the `ci-results/` prefix. Both are supported.
The tool hashes the ZIP members directly and rejects unexpected members:

```sh
python3 ci/ci-artifact-evidence.py verify-zip /path/to/artifact.zip
python3 ci/ci-artifact-evidence.py verify-zip /path/to/artifact.zip \
  --public-key /trusted/assurance-public.pem --require-signature
```

The existing downloader preserves compatibility with earlier archived runs
without outer seals. When a seal exists, it is verified automatically during
artifact download and `ci artifacts_verify`. To require the new format:

```sh
automation-workflow ci artifacts_verify -- --require-ci-seal
```

To require a trusted outer signature:

```sh
automation-workflow ci artifacts_verify -- \
  --require-ci-seal --ci-public-key /trusted/assurance-public.pem
```

`verify-zip` and downloader checks do not extract untrusted ZIP members to the
working tree. The archive's metadata and ZIP container bytes are not
signed; signatures authenticate the specified **uncompressed evidence files**
and the set of their relative paths. Repackaging without changing files does
not invalidate the signature. Provider run metadata from the REST API is not
covered unless it is explicitly recorded inside `ci-results/`.

## Security boundaries and limitations

* Unsigned SHA-256 inventories detect accidental/post-seal changes but can be
  recomputed by someone controlling the artifact. Signed manifests resist
  that attack only with an independently trusted public key.
* The seal inventories **files actually archived at sealing time**. It cannot
  establish that a log was collected in the first place; quality gates and
  required stage logs must separately enforce evidence completeness.
* Hosted CI platform/web-console logs, ephemeral runner internals and data
  outside `ci-results/` are not included. Collect needed logs into
  `ci-results/` before sealing, subject to secret-redaction policy.
* Source revisions, container IDs and image hashes are claims collected from
  the executing environment, not independent attestation of the runner.
* A signed artifact is not by itself evidence that its tests passed. Inspect
  `run.json`, native reports and stage exit codes separately.
* GitHub upload-artifact is configured to include hidden evidence files so
  its archive inventory matches the seal. Hidden files can contain secrets;
  keep them out of `ci-results/` and review reports before publishing.
* Never put credentials, Docker TLS client keys, or signing private keys in
  the evidence tree. CI logs should be reviewed for secret leakage before
  publication; use controlled access and retention periods.

## Local Ed25519 key provisioning through `automation-workflow`

The `ci evidence_keys_generate` workflow is a deliberate **development/test**
convenience. It is not a trusted signing service and it never runs during an
ordinary CI job. The generated private key is unencrypted (OpenSSL PKCS#8),
so **do not use it as a production assurance key on a shared workstation or
CI runner**. Production keys should be managed by a separately controlled
signer or hardware-backed service with a documented issuance/rotation/revocation
policy. Never commit private keys or put them in the evidence ZIP.

The destination is required and must be outside the source checkout, CI
artifact folders and `CI_RESULTS_DIR`. It must be an owner-only directory
(mode `0700`; created if absent). The private file uses `0600`; the public
file uses `0644`. Existing key files are never overwritten and directory
symlinks are rejected. The CLI uses OpenSSL's Ed25519 implementation.

Example with a **throwaway** local keypair:

```sh
KEY_DIR="$(mktemp -d /tmp/vigilia-keys.XXXXXX)"
# mktemp creates an owner-only directory.
automation-workflow ci evidence_keys_generate -- --directory "$KEY_DIR"
PRIVATE="$KEY_DIR/assurance-private.pem"
PUBLIC="$KEY_DIR/assurance-public.pem"
automation-workflow ci evidence_keys_check -- \
  --private-key "$PRIVATE" --public-key "$PUBLIC"
automation-workflow ci evidence_keys_fingerprint -- --public-key "$PUBLIC"
```

The public key must be copied to an **independent trusted** location before
any authenticity decision. The key's fingerprint printed by the tool is the
SHA-256 of the DER-encoded Ed25519 SubjectPublicKeyInfo, matching the
`public_key_spki_sha256` value in the evidence signature descriptors.
The descriptor's own fingerprint is NOT proof that the key is trusted.

The following workflows wrap the existing evidence tools (arguments are
forwarded after `--`, and their exit statuses are preserved):

```sh
automation-workflow ci evidence_report_seal -- report_workflow-automation-engine
automation-workflow ci evidence_report_sign -- report_workflow-automation-engine \
  --private-key "$PRIVATE" --public-key "$PUBLIC"
automation-workflow ci evidence_report_verify -- report_workflow-automation-engine \
  --public-key /independently/trusted/public.pem --require-signature

automation-workflow ci evidence_artifact_seal -- ci-results
automation-workflow ci evidence_artifact_sign -- ci-results \
  --private-key "$PRIVATE" --public-key "$PUBLIC"
automation-workflow ci evidence_artifact_verify -- ci-results \
  --public-key /independently/trusted/public.pem --require-signature
# or verify a downloaded GitHub/GitLab ZIP without extraction:
automation-workflow ci evidence_artifact_verify_zip -- /path/to/ci-artifact.zip \
  --public-key /independently/trusted/public.pem --require-signature
```

Generate/sign/verify workflows do not run without an explicit user invocation.
Run `vigilia` in a disposable environment for the integration test described
in `vigilia/specifications/20_vigilia/60_evidence_workflows.module.yml`.
The test generates keys under `/tmp` and removes them on completion.

# Resolved shell export contract

`workflow --export-sh` compiles the shell operations selected during workflow
planning into a standalone Bash program. The workflow source remains the
canonical process knowledge. The exported program is a derived, specialized
artifact, not a translation of arbitrary Perl or Python code.

The exporter must preserve the order of selected operations, distinguish shell
source from literal arguments and metadata, and keep role, privilege, timeout
and background policies independent. Generated `--help` and `--dry-run`
must not evaluate operation source. Export planning must not probe build trees
on the generation host or remote hosts. Arbitrary plugin code is trusted and
can still perform actions outside the scheduling interface.

Export without a role selector retains the legacy flattened local projection;
`--export-role 0` retains supported transports; a name or number selects a
single role and removes its transport. The flattened projection is not an
assertion of multi-host equivalence. Unknown roles, unsupported operation
policies, and incompatible output modes should be rejected rather than silently
omitted. A single-role script can run without the workflow engine but retains
its external tool, filesystem and authentication prerequisites.

The generated script is executable Bash, not POSIX sh. Its strict error policy
is explicit. The initial contract is resolved-plan replay, not preservation of
arbitrary runtime decisions. Verification of equivalent observed behavior is
an independent `vigilia` activity; neither export nor sealing alone establishes
correctness or certification.

## Invocation and replay

For an installed workflow configuration, select the target and operation as
usual, and supply an explicit output file (the name below is an example):

```bash
my-workflow target operation --export-sh=procedure.sh
bash -n procedure.sh
./procedure.sh --help
./procedure.sh --dry-run
./procedure.sh --verbose
```

The existing automatic filename conventions (`--export-sh`, `--export-sh=0`
and `--export-sh=1`) remain. Prefer an explicit path when workflow arguments
contain paths or sensitive information. `--export-sh=-` is not stdout export.
The published regular file has mode 0700, and a previous regular file is
atomically replaced only after successful rendering and Bash syntax validation.
Symlink and special-file destinations are refused. Publish to a trusted directory.

Use `--export-role 0` for orchestrated replay, or `--export-role ROLE` to
produce a single-role local projection. `--export-sudo` retains supported
privilege prefixes; the default deliberately omits them. `--export-help-page`
includes available workflow help literally, and `--export-verbose` retains
annotations. Generated `--verbose` and `--dry-run` display unexpanded shell
source rather than expanded arguments: expansion itself may execute commands.
Engine inspection modes such as `--dry-run`, `--dump-schedule`, interaction
reports, `--help`, `--verbose` and timing export are not composable with export.
Use the corresponding options on the generated script where available.

## Execution boundaries and migration

* Local shell source is evaluated in a persistent Bash context. The source
  is trusted code; this is not a sandbox. Bash strict mode is the replay
  contract, not a promise of equivalence to all native execution modes.
* The renderer retains literal SSH, Docker/Podman exec and tmux send-keys
  transports for orchestrated projection. Remote hosts need Bash. SSH and
  container operations launch separate shells; only literal standalone `cd`
  history is tracked. Shell state other than directory history (including
  arbitrary compound directory changes) is not tracked across these operations.
  tmux submission is asynchronous: it does not establish command completion.
* Privileged, timed and background operations use separate Bash processes;
  persistent shell state is not guaranteed across those boundaries. A leading
  directory change with those policies is refused. Background launch does not
  certify the eventual exit status of the operation.
* The complete build-tree command sequence is exported conservatively, without
  using generation-time rebuild probes; incremental build decisions are not
  translated. Direct actions from trusted Perl/Python implementations and help
  callbacks remain outside the exporter. Non-shell scheduled records, multiple
  schedule batches, arbitrary export prefixes and unsupported operation policies
  are refused. An earlier successfully published batch may already exist if a
  later batch is refused.
* `export_sh_variables` permits explicit shell references such as `"${BUILD_DIR}"`
  and conservative automatic substitution of complete literal argument words or
  absolute path prefixes in simple commands. Ambiguous source is refused; do not
  rely on the previous global regex substitution. Defaults apply to unset or
  empty parameters. Names must be valid non-reserved shell identifiers.
  Explicit reference quoting is the author's responsibility. Runtime parameter
  transport across privilege and remote boundaries is not supported.
* Sensitive variables are declared with `sensitive: true` or recognized by
  common credential-related names. Known literal sensitive values in selected
  source and exported metadata are refused. Supply required values through the
  runtime environment. For inline SSH passwords from role configuration, supply
  `WORKFLOW_SSH_PASSWORD_N` (N is the role number); the script invokes
  `sshpass -e`. Prefer SSH key authentication. Secret detection is conservative
  and incomplete: review the generated artifact and generation environment;
  arbitrary secrets in source, environment or filenames cannot be inferred.

## Verification and provenance

The format identifier and SHA-256 of the public replay payload are included in
script comments. This digest identifies the projection comment, parameter
initialization and operation body, excluding the wrapper/help and digest line.
It is not a signature, source revision, complete execution-plan digest or
assurance approval. Seal the entire script and the original source revision
separately when collecting evidence for independent review.

```bash
python3 ci/tests/test-workflow-export-sh.py
bash ci/run-preliminary-specification.sh workflow-export-sh-regression /tmp/workflow-export-sh-report
```

The focused suite loads the actual renderer from `bin/workflow`, exercises
literal data and Bash evaluation boundaries, checks private atomic publication
and compares local replay with a direct strict-Bash reference. It uses a mock
SSH transport; it is not proof of equivalence for all real transports. The
existing feature-export Vigilia specifications cover engine integration, role
projection, generated help, dry-run and verbose behavior. The native CI
preliminary stage records the focused regression suite using Vigilia. Full
native-versus-exported workflow equivalence, particularly with real transports,
requires additional application-specific Vigilia assertions.

## Export manifest and role artifact sets

New format-1 artifacts include a canonical JSON manifest comment in the
hashed replay payload. It inventories the selected/excluded operation counts,
role count, transport types, renderer-introduced tools, parameter names and
required runtime credential names. It deliberately omits command source,
credential values and host names. It does not infer tools invoked by arbitrary
shell programs, target capabilities or arbitrary filesystem dependencies.
Successful rendering establishes syntactic exportability within the supported
contract, not successful target execution.

The source-checkout artifact helper reads the manifest without executing Bash:

```bash
python3 ci/workflow-export-artifacts.py inspect procedure.sh
python3 ci/workflow-export-artifacts.py per-role --output-directory exports \
    --role 1 --role 2 -- my-workflow target operation
```

The role set is published in a new private directory with numbered scripts and
an index containing full-script and payload hashes. Each selected role is
planned independently: this is not a distributed runtime scheduler or a
snapshot of one atomic multi-role plan. Review the selectors and any
non-deterministic plugin planning before use. Parameter values are supplied
through the existing runtime environment mechanism, not the helper's argument
list. Keep the parent directory trusted and inspect all scripts before transfer.

The shared operation input record now serves native scheduling (including
inspection) and the Bash exporter. Native string lowering, cwd-dependent
policies, build-tree decisions and execution modes remain distinct. A full
unified execution plan, with versioned semantics for native runtime state and
non-shell operations, is a further migration, not an implied change to existing
native behavior.

## Native and real-transport verification

The [execution tutorial](../tutorials/workflow-execution-and-composition.md#export-and-replay-a-procedure)
now exercises native and exported procedures independently and compares literal
arguments, file contents, working directories and the exact failure boundary.
Engine diagnostic output is not treated as application stdout. The
[spring–mass exercise](../tutorials/spring-mass-export.md) adds an independent
physical contract and replay evidence. Both run in the technical tutorial suite.

Optional transport verification requires existing, explicitly authorized local
images, a dedicated SSH test account with host keys already trusted, or tmux.
Each requested test fails rather than falling back to a mock; unrequested tests
are skipped. The SSH fixture creates and removes only its own scratch directory;
containers have no host mounts, no network and no image pull. The tmux fixture
uses an isolated server and waits for an application artifact, not send-keys
completion. Run any appropriate combination:

```bash
WV_EXPORT_DOCKER_IMAGE=ubuntu:24.04 python3 ci/tests/test-workflow-export-transports.py
WV_EXPORT_PODMAN_IMAGE=ubuntu:24.04 python3 ci/tests/test-workflow-export-transports.py
WV_EXPORT_SSH_DESTINATION=reviewer@test-host python3 ci/tests/test-workflow-export-transports.py
WV_EXPORT_TMUX=1 python3 ci/tests/test-workflow-export-transports.py
```

These are real exporter transport checks, not native-vs-replay equivalence tests
for all remote policies. Review your environment and use disposable resources.

## Artifact identity and independent assurance

The artifact helper can retain a reviewed script and bind its full SHA-256 to a
finished, nonempty Vigilia run before sealing. Record the expected hash from a
trusted source independently. These commands do not execute the script, sign
anything, or claim that the report exercised the script; the applicable test
specification must explicitly verify that relationship.

```bash
python3 ci/workflow-export-artifacts.py attach report procedure.sh --expected-sha256 "$reviewed_sha256"
python3 ci/workflow-export-artifacts.py verify-binding report --expected-sha256 "$reviewed_sha256"
```

The binding records run and journal hashes and the public replay manifest. It
refuses already sealed reports and verifies the full script including its
wrapper. The existing evidence inventory covers the retained files. Use
[assurance preparation, signing and approval](../../ci/CI-EVIDENCE.md) with an
independently reviewed requirements catalog and policy if the engineering
claim requires approval. Sealing the artifact binding does not establish
coverage, authenticity, equivalence, or certification on its own. Never retain
credentials or private keys in the evidence directory.

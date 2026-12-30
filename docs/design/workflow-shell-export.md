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

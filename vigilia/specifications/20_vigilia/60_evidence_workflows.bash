#!/usr/bin/env bash
# Real end-to-end workflows for ephemeral keys, report/CI seals and signatures.
# Intentionally operates in /tmp: never provisions keys in the checkout.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

work=$(mktemp -d /tmp/vigilia-evidence-workflows.XXXXXX)
trap 'rm -rf -- "$work"' EXIT
# Use the actual project-specific engine/configuration from this checkout.
# Do not depend on a developer's installed aliases or modify their HOME.
mkdir "$work/bin"
ln -s "$PWD/bin/workflow" "$work/bin/automation-workflow"
cp "$PWD"/configured-workflows/automation-{configuration,commands,commands-documentation,commands-git-rewrite.py,commands-ci.py} "$work/bin/"
mkdir "$work/bin/automation-configuration-data"
cp "$PWD"/configured-workflows/automation-configuration-data/*.yml "$work/bin/automation-configuration-data/"
export PATH="$work/bin:$PATH"
keys="$work/keys"
report="$work/test-report"
outer="$work/ci-bundle"
mkdir -p "$report/successes/00001" "$outer/run.fixture"

fail() { echo "FAIL: $*" >&2; exit 1; }
expect_failure() {
    if "$@" >"$work/expected-failure.log" 2>&1; then
        fail "unexpected success: $*"
    fi
}

# Use the actual v1 recorder, not a fabricated JSON fixture.  This verifies
# the journal/run.json lifecycle used by report evidence.py.
PERL5LIB="$PWD/perl${PERL5LIB:+:$PERL5LIB}" perl - "$report" <<'PERL'
use strict;
use warnings;
use Neurospaces::Tester::ResultRecorder;
my $rec = Neurospaces::Tester::ResultRecorder->new(directory => $ARGV[0]);
my $test = {description => 'ephemeral evidence workflow fixture'};
$rec->register_definitions([{name => 'evidence-workflows/summary.yml', command_definitions => [{
    command_tests => [$test],
}]}]);
$rec->record_test($test, {status => 'passed'});
$rec->close();
$rec->finish(status => 'Finished', exit_code => 0);
PERL
printf 'global:\n  status: Finished\n' > "$report/report.yml"
printf '<testsuites/>\n' > "$report/junit.xml"
printf 'evidence from test fixture\n' > "$report/successes/00001/output.txt"

# Exercise the real automation-workflow adapters, never Python scripts directly.
automation-workflow ci evidence_keys_generate -- --directory "$keys" > "$work/key-output.txt"
private="$keys/assurance-private.pem"
public="$keys/assurance-public.pem"
[[ $(stat -c '%a' "$keys") == 700 ]] || fail 'key directory permissions'
[[ $(stat -c '%a' "$private") == 600 ]] || fail 'private key permissions'
automation-workflow ci evidence_keys_check -- \
    --private-key "$private" --public-key "$public"
expect_failure automation-workflow ci evidence_keys_generate -- --directory "$keys"

# Two independent trust anchors: selecting the wrong public key must fail.
automation-workflow ci evidence_keys_generate -- --directory "$keys" --label other > /dev/null
wrong_public="$keys/other-public.pem"

automation-workflow ci evidence_report_seal -- "$report"
automation-workflow ci evidence_report_sign -- "$report" \
    --private-key "$private" --public-key "$public"
automation-workflow ci evidence_report_verify -- "$report" \
    --public-key "$public" --require-signature
expect_failure automation-workflow ci evidence_report_verify -- "$report" \
    --public-key "$wrong_public" --require-signature

# Outer inventory includes the nested signed report and the CI job log.
cp -a -- "$report" "$outer/run.fixture/report"
printf 'make check: passed\n' > "$outer/run.fixture/make-check.log"
automation-workflow ci evidence_artifact_seal -- "$outer"
automation-workflow ci evidence_artifact_sign -- "$outer" \
    --private-key "$private" --public-key "$public"
automation-workflow ci evidence_artifact_verify -- "$outer" \
    --public-key "$public" --require-signature

# Verify the collected ZIP, not a separately extracted copy.
python3 - "$outer" "$work/evidence.zip" <<'PY'
import pathlib, sys, zipfile
root, target = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(root.rglob('*')):
        if path.is_file():
            archive.write(path, path.relative_to(root))
PY
automation-workflow ci evidence_artifact_verify_zip -- "$work/evidence.zip" \
    --public-key "$public" --require-signature

# A late mutation must be caught; an untrusted key must never be accepted.
expect_failure automation-workflow ci evidence_artifact_verify_zip -- "$work/evidence.zip" \
    --public-key "$wrong_public" --require-signature
printf 'later unsealed content\n' >> "$outer/run.fixture/make-check.log"
expect_failure automation-workflow ci evidence_artifact_verify -- "$outer" \
    --public-key "$public" --require-signature

# Neither the private key nor its original public key may be part of evidence.
! find "$outer" -type f -name '*private.pem' -print -quit | grep -q . ||
    fail 'private key leaked into CI evidence'

printf 'PASS: automation-workflow Ed25519 provisioning and signed report/CI evidence lifecycle\n'

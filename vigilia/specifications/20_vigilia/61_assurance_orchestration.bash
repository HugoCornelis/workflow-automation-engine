#!/usr/bin/env bash
# Real workflow dispatch and fail-closed assurance lifecycle with disposable keys.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
scenario=${1:?Expected success, incomplete, tamper or separation}
work=$(mktemp -d /tmp/vigilia-assurance-orchestration.XXXXXX)
trap 'rm -rf -- "$work"' EXIT
# Use the actual project-specific engine/configuration from this checkout.
# Do not depend on a developer's installed aliases or modify their HOME.
mkdir "$work/bin"
ln -s "$PWD/bin/workflow" "$work/bin/automation-workflow"
cp "$PWD"/configured-workflows/automation-{configuration,commands,commands-documentation,commands-git-rewrite.py,commands-ci.py} "$work/bin/"
mkdir "$work/bin/automation-configuration-data"
cp "$PWD"/configured-workflows/automation-configuration-data/*.yml "$work/bin/automation-configuration-data/"
export PATH="$work/bin:$PATH"
fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
expect_failure() {
    if "$@" >"$work/expected-failure.log" 2>&1; then
        fail "unexpected success: $*"
    fi
}

python3 ci/tests/assurance-orchestration-fixture.py "$work/fixture" \
    --case "$([[ "$scenario" == incomplete ]] && echo incomplete || echo success)"
report="$work/fixture/report"
catalog="$work/fixture/catalog.json"
policy="$work/fixture/policy.json"
keys="$work/keys"
mkdir -m 700 "$keys"
for label in signer reviewer untrusted; do
    automation-workflow ci evidence_keys_generate -- --directory "$keys" \
        --label "$label" > /dev/null
done
signer_private="$keys/signer-private.pem"
signer_public="$keys/signer-public.pem"
reviewer_private="$keys/reviewer-private.pem"
reviewer_public="$keys/reviewer-public.pem"
untrusted_public="$keys/untrusted-public.pem"
approvals="$work/approvals"
mkdir -m 700 "$approvals"

prepare=(automation-workflow ci assurance_prepare -- "$report" \
    --catalog "$catalog" --policy "$policy")
sign=(automation-workflow ci assurance_sign -- "$report" \
    --catalog "$catalog" --policy "$policy" \
    --private-key "$signer_private" --public-key "$signer_public")
approve=(automation-workflow ci assurance_approve -- "$report" "$approvals" \
    --trusted-catalog "$catalog" --trusted-policy "$policy" \
    --evidence-public-key "$signer_public" \
    --approver-private-key "$reviewer_private" \
    --approver-public-key "$reviewer_public" \
    --approver-id independent.reviewer \
    --scope 'Approved only for this disposable run and its policy')
verify_approval=(python3 ci/assurance-approval.py verify "$report" "$approvals" \
    --trusted-policy "$policy" --trusted-catalog "$catalog" \
    --evidence-public-key "$signer_public" \
    --approver-public-key "$reviewer_public")

case "$scenario" in
    success)
        "${prepare[@]}" --require-satisfied
        [[ -s "$report/assurance-assessment.json" ]] || fail 'missing assessment'
        [[ -s "$report/evidence-manifest.json" ]] || fail 'missing report seal'
        [[ ! -e "$report/evidence-manifest.sig" ]] || fail 'prepare signed automatically'
        expect_failure "${prepare[@]}" --require-satisfied
        "${sign[@]}" --require-satisfied
        [[ ! -e "$approvals/assurance-approval.json" ]] || fail 'sign approved automatically'
        expect_failure "${sign[@]}" --require-satisfied
        before=$(sha256sum "$report/evidence-manifest.json")
        expect_failure "${approve[@]}" # approval requires an explicit confirmation
        "${approve[@]}" --confirm-approval
        "${verify_approval[@]}"
        [[ $(sha256sum "$report/evidence-manifest.json") == "$before" ]] ||
            fail 'approval mutated signed report'
        [[ ! -e "$report/assurance-approval.json" ]] ||
            fail 'approval was stored inside sealed report'
        expect_failure "${approve[@]}" --confirm-approval
        ;;
    incomplete)
        # An incomplete mandatory test never satisfies strict policy coverage.
        expect_failure "${prepare[@]}" --require-satisfied
        [[ ! -e "$report/evidence-manifest.json" ]] || fail 'incomplete run sealed despite strict gate'
        expect_failure "${prepare[@]}" # partial state must not be overwritten
        # A separate fresh run can still be sealed as descriptive failure evidence.
        python3 ci/tests/assurance-orchestration-fixture.py "$work/other" --case incomplete
        report="$work/other/report"
        catalog="$work/other/catalog.json"
        policy="$work/other/policy.json"
        automation-workflow ci assurance_prepare -- "$report" \
            --catalog "$catalog" --policy "$policy"
        automation-workflow ci assurance_sign -- "$report" \
            --catalog "$catalog" --policy "$policy" \
            --private-key "$signer_private" --public-key "$signer_public"
        expect_failure automation-workflow ci assurance_approve -- "$report" "$approvals" \
            --trusted-catalog "$catalog" --trusted-policy "$policy" \
            --evidence-public-key "$signer_public" \
            --approver-private-key "$reviewer_private" \
            --approver-public-key "$reviewer_public" \
            --approver-id independent.reviewer \
            --scope 'Cannot approve incomplete assurance' --confirm-approval
        [[ ! -e "$approvals/assurance-approval.json" ]] || fail 'incomplete approved'
        ;;
    tamper)
        "${prepare[@]}" --require-satisfied
        "${sign[@]}" --require-satisfied
        printf 'unexpected modification\n' >> "$report/assertion-output.txt"
        expect_failure "${approve[@]}" --confirm-approval
        expect_failure automation-workflow ci evidence_report_verify -- "$report" \
            --public-key "$signer_public" --require-signature
        [[ ! -e "$approvals/assurance-approval.json" ]] || fail 'tamper allowed approval'
        ;;
    separation)
        "${prepare[@]}" --require-satisfied
        "${sign[@]}" --require-satisfied
        # The independent approval code rejects using evidence key for review.
        expect_failure automation-workflow ci assurance_approve -- "$report" "$approvals" \
            --trusted-catalog "$catalog" --trusted-policy "$policy" \
            --evidence-public-key "$signer_public" \
            --approver-private-key "$signer_private" \
            --approver-public-key "$signer_public" \
            --approver-id independent.reviewer \
            --scope 'Must reject same key' --confirm-approval
        expect_failure automation-workflow ci assurance_approve -- "$report" "$approvals" \
            --trusted-catalog "$catalog" --trusted-policy "$policy" \
            --evidence-public-key "$untrusted_public" \
            --approver-private-key "$reviewer_private" \
            --approver-public-key "$reviewer_public" \
            --approver-id independent.reviewer \
            --scope 'Must reject untrusted signer' --confirm-approval
        [[ ! -e "$approvals/assurance-approval.json" ]] || fail 'untrusted signature approved'
        ;;
    *) fail "Unknown scenario: $scenario" ;;
esac
printf 'PASS: independent assurance orchestration scenario %s\n' "$scenario"

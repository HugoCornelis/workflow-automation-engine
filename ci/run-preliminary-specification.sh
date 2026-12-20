#!/usr/bin/env bash
# Invoke one native specification after bootstrap. The stage plan owns which
# modules to run; this bridge owns only invocation and report acceptance.
set -euo pipefail
if (( $# != 2 )) || [[ ! $1 =~ ^[a-z][a-z0-9-]*$ ]]; then
    echo "Usage: $0 STAGE REPORT_DIRECTORY" >&2
    exit 2
fi
stage=$1
report=$2
cd -- "$(dirname -- "$0")/.."
export NEUROSPACES_HARNESS_OPTION_EMAIL=0 WORKFLOW_NO_COLOR=1
if [[ -e $report || -L $report ]]; then
    echo "Refusing to reuse preliminary report directory: $report" >&2
    exit 2
fi
mkdir -p -- "$(dirname -- "$report")"
mkdir -- "$report"
# Do not apply the main profile, regex or exact module selection here. The
# separate library is never traversed by the main unfiltered full profile.
# Retain partial/failed reports, but never accept them as successful gates.
bin/vigilia --config-filename ./ci/preliminary-vigilia.config \
    --module "$stage.module.yml" --console-type linear --output-xml-junit \
    --reporting-directory "$report"
perl ci/validate-report.pl "$report/report.yml"
python3 ci/validate-junit.py "$report/junit.xml"
python3 ci/validate-run-metadata.py "$report/run.json"

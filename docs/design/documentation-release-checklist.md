# Documentation release acceptance checklist

[Design records](README.md) · [Documentation roadmap](documentation-roadmap.md)

Every checked-in document should describe the revision with which it is
distributed. Use this checklist before marking a new documentation revision
accepted. A passing original D0–D12 revision does not constitute a test of
later modifications.

## 1. Offline document checks

From the checkout, with Python 3, Perl and Bash installed:

```bash
git diff --check
python3 ci/tests/test-documentation.py
python3 ci/tests/test-markdown-view.py
python3 ci/tests/test-document-workflows.py AdapterTests
python3 ci/tests/test-technical-tutorials.py --validate-only
python3 ci/check-documentation.py validate --source-only
```

The check validates ordinary local inline Markdown links and headings,
README reachability, explicit distribution coverage and Bash syntax of marked
documents. It does not check external websites, reference-style or HTML
links, rendering of arbitrary documents or runtime semantics. The Markdown
viewer test checks scheduled arguments and viewer behavior with test doubles.
With Pandoc, LaTeX and Poppler installed, additionally verify actual pagination
and paper size using:

```bash
WV_MARKDOWN_REAL_PDF=1 python3 ci/tests/test-markdown-view.py
```

Install the optional documentation tooling on Ubuntu/Debian if necessary:

```bash
sudo apt install python3-reportlab poppler-utils
python3 ci/check-documentation.py validate
```

Regenerate the portable builtin snapshot when a help handler changes:

```bash
python3 ci/documentation-manual.py --write
python3 ci/check-documentation.py manuals
git diff --stat
```

Inspect the PDF visually. Its content pin and entry inventory detect obsolete
snapshots; they are not a digital signature or a complete PDF layout test.
The generator extracts named help handlers from trusted engine source.
It does not load project code or discover project-specific configured sessions.

## 2. Installed workflows and beginner exercises

Install the native engines and the repository automation configuration as
described in the [installation guide](../installation.md). Then:

```bash
automation-workflow documentation validate --help
automation-workflow documentation check_links
automation-workflow documentation check_manuals
automation-workflow documentation validate --dry-run -- --source-only
WV_DOCUMENT_REAL_ENGINE=1 python3 ci/tests/test-document-workflows.py \
    InstalledAdapterTests.test_installed_automation_configuration

python3 ci/tests/test-technical-tutorials.py --tutorial knowledge-authoring
python3 ci/tests/test-technical-tutorials.py --tutorial basic-workflow
python3 ci/tests/test-technical-tutorials.py --tutorial basic-vigilia
python3 ci/tests/test-technical-tutorials.py --tutorial basic-integrated
```

The tutorial runner uses the actual marked documentation in a disposable HOME
and working directory. It requires the normally installed tools. It is not
a sandbox.

Verify that the native current help and generated manual remain accurate:

```bash
workflow builtin ai_query --help
workflow builtin ai_document_query --help
workflow builtin manual builtin -- --no-output-pdf --no-view --no-include-interactions
automation-workflow builtin manual demo -- --no-view
```

No AI request is required by these help/manual operations. Native PDF
generation requires the usual Pandoc/LaTeX dependencies, separate from the
source-derived portable reference. Review the README and beginner guides
with a person unfamiliar with either tool: can they install, find help,
preview, run, understand a failed check and generate a manual?

### Authoring lifecycle acceptance

The new [authoring tutorial](../tutorials/knowledge-authoring.md) must start
from a fresh workspace and disposable HOME. Review the JSON change plans and
source diffs. The exercise must demonstrate nonmutating preview, validated
source creation, execution only after review, independent expected behavior,
intentional failure, rejection of the proposed observed-output correction,
recovery without changing the requirement, finalized reports and seals.
Check that the multiplexer transcript is present and contains no unexpected
NUL bytes. Record whether an unfamiliar user can follow this path without
undocumented setup. A syntax-only pass is not equivalent to native execution.

For AI documentation, distinguish live requests from deterministic offline
regressions. A reviewer should identify the data sent to an external service,
where human acceptance happens, and why generated observations are not
requirements. Live AI examples are optional and must be explicitly authorized.

## 3. Advanced demonstration and CI

Run the [demo](../demos/retained-collection.md) and review retained results:

```bash
automation-workflow demo retained_collection -- --trusted --show
automation-workflow ci run smoke -- --test-only
```

Routine development may rely on focused tests and smoke; before release,
run regression and the existing full CI profile in a properly provisioned,
disposable environment (including Docker/remote prerequisites for specifications
that need them). The shared CI build/install stage uses strict CPAN testing;
use a clean runner rather than relying on an existing installation marker.
Record actual results from the tested revision, not historical assertion counts.
For local profiles and the explicit full-suite guard see the [CI guide](../../ci/README.md).
Browser integration tests are optional targeted checks with the documented
Playwright environment. Do not ignore unexpected failures; intentional
mismatches are expected only where an outer test verifies them explicitly.

## 4. Source distribution

From the configured checkout, build the release archive:

```bash
make dist
```

The existing dist hook uses `vigilia` to generate HTML; it needs the build
environment. The static distribution inventory check is not proof that the
archive was produced successfully. Extract the generated tarball in a fresh
temporary directory, and substitute the actual archive filename and extracted
root:

```bash
archive="$PWD/workflow-automation-0.1.0-alpha.tar.gz"
dist_check=$(mktemp -d)
tar -xzf "$archive" -C "$dist_check"
dist_root="$dist_check/workflow-automation-0.1.0-alpha"
python3 "$dist_root/ci/check-documentation.py" links --root "$dist_root"
python3 "$dist_root/ci/check-documentation.py" manuals --root "$dist_root"
python3 "$dist_root/ci/check-documentation.py" validate --root "$dist_root"
python3 "$dist_root/ci/tests/test-technical-tutorials.py" --validate-only
```

Review the archive listing and use a disposable clean installation environment
to follow the bundled installation and beginner instructions. Record the
revision, results, environment and unresolved omissions. Only mark the
consolidation accepted after the relevant native and distribution checks.

## 5. Acceptance record

Record the source Git SHA, tool versions, environment, commands, exit codes,
report locations, archive identity and any skipped or failed checks. Distinguish
static checks, installed native tutorial execution, optional live AI tests,
full cross-distribution verification and independent user feedback. Record
which audience path the reviewer followed, unclear prerequisites, and the
resolution or remaining limitation. Do not mark an unexecuted check as passed.

For contributions, see [CONTRIBUTING](../../CONTRIBUTING.md).

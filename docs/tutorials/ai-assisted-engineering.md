# AI-assisted engineering

[Technical tutorials](README.md) · [AI query reference](../workflow-ai-queries-and-builtins.md)

## Teaser: develop and explore executable knowledge with AI

Use an assistant to draft process knowledge (a plugin, help and completor) or product knowledge (a test specification), then review and execute those artifacts independently. Use the existing manual-query builtins to explore documented workflows. A model's answer is a proposal, not the authority for an operation or assertion outcome. Review proposed changes in Git against the revision of the shared knowledge base before accepting them.

## 1. Give an assistant a precise task

For example, provide the reviewed local sources from the [extension programming](workflow-extension-programming.md) and [specification development](vigilia-specification-development.md) tutorials with this prompt:

> Draft a Python `workflow` plugin that creates an artifact containing a supplied build mode. Use the existing scheduling interface, a help function and a completor. Validate arguments and quote shell data. Separately draft a `vigilia` YAML module verifying the exact artifact content and exit status. Identify assumptions and do not execute or install anything.

Review generated names against the registry, check the actual APIs, reject unreviewed shell interpolation and decide whether the expected behavior is correct. The proposed artifact may be tested without an AI account. For example, the following marked blocks exercise a representative *reviewed* proposed change, not a live model response.

<!-- workflow: id=reviewed-change tags=tutorial,local,ci:smoke,ci:regression -->
```bash
workflow builtin project_start wv-review
workflow builtin configuration_install -- --commands --no-bash-completion --engine-path "$(command -v workflow)"
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
wv-review-workflow builtin target_add build 'Reviewed build procedure' -- --install-commands-python
cat > wv-review-commands-build.py <<'PY'
import shlex

def build_mode(argv):
    mode = argv[0] if argv else 'debug'
    if len(argv) > 1 or mode not in ('debug', 'release'):
        raise ValueError('expected debug or release')
    execute_command("printf '%s' " + shlex.quote(mode) + ' > mode.txt')

def build_mode_help(command, argv):
    return 'Record the selected build mode.'

def build_mode_completor(command, argv, analysis):
    return {'debug': 'Debug', 'release': 'Release'}
PY
wv-review-workflow build mode release --dry-run
test ! -e mode.txt
wv-review-workflow build mode release
mkdir -p vigilia/specifications
cat > vigilia.config <<'PERL'
return {core_directory => './', description => 'Reviewed proposal', package => {name => 'review-demo', version => 'demo'}};
PERL
cat > vigilia/specifications/mode.module.yml <<'YAML'
---
name: mode.module.yml
description: Required release mode
command_definitions:
  - description: Read mode artifact
    command: /bin/cat
    arguments: [mode.txt]
    command_tests:
      - description: Release mode is required
        read: {exact: release}
        exit_code: 0
        timeout: 5
YAML
vigilia --console-type linear --output-xml-junit --reporting-directory report-pass
vigilia-validate-junit report-pass/junit.xml
```
<!-- workflow: end -->

## 2. Generate native source proposals with the implemented authoring commands

The optional native AI interfaces produce JSON source-change proposals using
the same generators as offline authoring. They do not execute or write the
proposed workflow or test. For example, after the marked exercise, in the same
retained configuration and with an approved requirements file:

```bash
wv-review-workflow builtin workflow_generate build record -- \
    --prompt 'Propose a procedure recording the reviewed build mode' --context mode.txt
vigilia specification-generate mode --requirements requirements.md \
    --prompt 'Propose an independent assertion for the required mode'
```

These are live API requests, not part of regression tests. For this exercise,
prepare `requirements.md` independently, for example:

```text
REQ-MODE: mode.txt shall contain exactly release, without a trailing newline.
Reading the artifact shall exit with status 0.
```

In a real project use the approved requirement source instead; observed artifacts are context,
not acceptance criteria. Inspect every proposed change and any unresolved
requirements. Accept only by explicitly reproducing the reviewed values through
the offline authoring interface or editing the source. See
[knowledge authoring](../user-guide/knowledge-authoring.md) for the trust
boundary and credential setup.

## 3. Query existing knowledge with the implemented builtins

The following examples are optional and **not executed in regression tests**. From your own installed project, use its launcher to generate/query its manual; from the repository root, query the existing builtin manual:

```bash
wv-review-workflow builtin ai_query 'What operations does the build target expose?'
workflow builtin ai_document_query workflow-engine-manual-builtin.pdf \
    'Explain the scheduling API and suggest a dry-run inspection.'
```

The first command requires the PDF-generation dependencies; both use an external API and send the relevant PDF and question to the configured endpoint. Do not upload secrets, proprietary data or unapproved materials. Use the documented secure token configuration or `OPENAI_API_KEY` rather than a key in shell history. The `wv-review-workflow` launcher exists only while the temporary project HOME is retained; use your own project's launcher afterwards.

For product knowledge, supply an existing approved PDF generated by `vigilia` to `ai_document_query`. For diagnosis, give an assistant a bounded, reviewed excerpt of native evidence or the project CI `diagnose` output. Verify the proposed diagnosis against source and actual test results. There is no general builtin that automatically installs generated plugins, queries every repository artifact, or approves evidence; see the [implemented versus proposed interfaces](../workflow-ai-queries-and-builtins.md).

## 4. Review the proposal against independent criteria

Keep these four tasks distinct; use the native proposal commands for the first
two, the manual query interface for the third, and an external assistant or
human source review for the fourth. Native authoring does not implement a
separate AI review/approval command.

| Task | Example prompt (adapt to reviewed source and context) |
| --- | --- |
| Process generation | Propose a local operation that validates mode arguments and writes the artifact. Preserve the existing role and identify unresolved dependencies. Do not execute it. |
| Product generation | Using only the independent requirement, propose exact output and exit assertions. Identify gaps; do not infer expected output from the current product. |
| Query | Which documented operation produces the artifact? Cite the relevant source or manual section and distinguish assumptions from facts. |
| Review | Compare this proposed diff with the requirement and existing interfaces. List missing negative cases, unsafe shell interpolation, execution boundaries and unresolved assumptions. Do not approve it. |

A reviewer should be able to explain why an expectation is independent of the
procedure. Reject a proposal such as `--expect-exact debug` when the approved
requirement is `release`, even if the current product produces `debug`.
Likewise reject a procedure that inserts raw user arguments into shell code or
requests credentials not needed for the task. Do not accept fabricated APIs,
missing reference data or silent changes to scope. Ask for clarification or
reproduce a smaller proposal with offline authoring instead.

The [native authoring tutorial](knowledge-authoring.md) demonstrates rejection
of an observed-output correction, with no live model call. For formal review,
retain the source revision, requirements, reviewer decision and verification
evidence; use the [assurance policy](../vigilia-assurance-policy.md) for
independent approval where required. AI commentary is not that approval.

## 5. Make the knowledge executable and reviewable

Add reviewed examples as named [document workflows](../document-workflows.md).
Use `automation-workflow documentation workflow_validate DOCUMENT.md` to check
the markers and shell syntax (with the repository automation configuration
installed), or the [document processor](../document-workflows.md#operations).
The separate `builtin workflow_validate` checks workflow implementation sources,
and `vigilia specification-validate` checks declarative test sources. Review the
proposals and add independent assertions to the product library. A syntax check
is not a security review. A passing test is not a proof of complete coverage
or authorization.

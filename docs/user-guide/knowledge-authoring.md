# Executable knowledge authoring

Workflow encodes process knowledge; Vigilia encodes product knowledge. Authoring
produces native source, not a second runtime representation. Generate a proposal,
inspect it, validate, review the Git diff, accept the source and only then execute
or verify it. Use a disposable trusted project for experimentation.

## Workflow

Start with an existing installed project launcher (called `demo-workflow` here)
and an existing target `build`. Discover templates and create a proposal:

```bash
demo-workflow builtin workflow_templates
demo-workflow builtin workflow_add build kernel -- \
    --command 'make defconfig' --command 'make -j8' \
    --description 'Build the kernel' --preview
```

Remove `--preview` to write the implementation and registry. `--output-json`
returns the applied change plan; `--editor` opens the implementation after writing.
An existing registered Python/Perl file can be selected with `--filename` instead
of `--py` (the default) or `--pl`. `--sh` creates an executable native shell file.
Commands are preserved as provided. For a complete Bash procedure use
`--from-file`, `--from-stdin` or `--from-document FILE --workflow-id ID`; these
schedule one `bash -c` invocation rather than splitting shell control flow.
`--sh` instead preserves an entire input script. `--bash-history 12-18,21`
selects saved history entries, not necessarily the current interactive history.
`--role NAME` uses a configured role in a generated Python/Perl implementation.
Document extraction uses the existing Markdown workflow parser (standard install
prefix or source checkout); review the imported source to avoid duplicate knowledge.

Parameterized Python operations can provide a typed argument parser, help and
completion with no custom parser boilerplate:

```bash
demo-workflow builtin workflow_add build kernel -- \
    --template parameterized --parameter jobs:integer:8 \
    --command 'make -j"$jobs"' --preview
```

Each command receives shell-quoted environment assignments; use quoted shell
variables, not `eval`. Shell scope across scheduled commands is not guaranteed.
The remote, Docker and tmux templates require an existing role. Other domain
patterns accept explicit commands; they do not invent a build, verification or
publication procedure. `workflow_author` is a line-oriented wizard (preview by
default; `--apply` writes). `workflow_edit SOURCE.py` opens and validates a source
file. `workflow_validate` checks registered sources, or accepts explicit source
relative filenames; `--trusted-perl` permits compile-time Perl code to run.

## Vigilia

From a configured library, create a module and add an independently established
requirement. A new module is standalone YAML by default; `--file-structured`
selects the older directory layout.

```bash
vigilia module-create basics 'Basic behaviour'
vigilia templates
vigilia command-add basics --command 'printf hello' \
    --description 'Greeting is hello' --expect-exact hello \
    --expect-exit-code 0 --requirement REQ-1 --preview
```

Remove `--preview` to write the specification. `--expect-text` matches literal
output, `--expect-regex` matches a pattern, and `--expect-from-file` reads an
independent exact reference. `--expect-file` and `--reference-file` compare
artifacts; use `--expect-prompt` to establish that the producer has finished
writing. For an interactive dialogue, use `--template interactive`,
`--expect-prompt`, `--send` (include the required line ending explicitly), and
an independent final read or exit expectation. Numerical, statistical and sweep
patterns verify the exit status of an independently reviewed comparator or driver;
they do not generate its scientific method. The Docker template assumes an existing
module harness. See the [specification reference](../reference/vigilia-specifications.md)
for advanced native constructs.

Observation is intentionally separate from specification. `--capture --preview`
executes a local shell command once under a ten-second timeout and proposes its
stdout and status. This is not a harness/PTY recording, and does not establish a
requirement. `--output-stdout` previews without writing (JSON change plan). With
explicit expectations, preview does not run the tested command. Correct the product
rather than changing an unchanged requirement. `command-update MODULE COMMAND
--assertion N --expect-exact TEXT` proposes an explicit replacement, and
`command-correct REPORT-DIRECTORY` proposes a correction of an unambiguous single
read assertion in a file-structured module. Both require `--apply` to write.
`vigilia author` prompts for one independent expectation; `--apply` writes.

```bash
vigilia specification-validate path/to/basics.module.yml
vigilia command-edit path/to/basics.module.yml
```

The validator checks the declarative authoring profile without executing tests,
converters or harnesses. Unknown extension fields are warnings by default and
errors with `--strict`. It is not a complete validator of every legacy or advanced
specification; executable Perl specifications are outside this profile.

## Review and editor integration

The shared planner reports before/after source and directories in JSON. It
preflights expected contents, refuses symlinks and rolls back ordinary write
failures. Serialize writers; multi-file plans are not crash-atomic or locked.
YAML rewrites can change presentation, ordering and comments: review the complete
Git diff. Editors use `WORKFLOW_EDITOR`, `VISUAL`, `EDITOR`, or `vi`; validation
reports issues after editing but does not revert the file. The source configuration
itself is trusted: loading a configured Workflow project may execute plugin
initialization even when a proposed procedure is not executed.

A YAML-aware editor can associate the versioned [authoring schema](../reference/vigilia-authoring.schema.json)
with selected declarative files. For example, with the VS Code YAML extension,
use workspace settings (adjust the schema path for the checkout):

```json
{"yaml.schemas":{"./docs/reference/vigilia-authoring.schema.json":["**/*.module.yml","**/command_definitions/*.yml"]}}
```

This common subset intentionally excludes some advanced native constructs. Use
native validation and the full reference when developing those. Emacs can use a
YAML language server with the same schema; Python and Perl remain native source.
A browser/GUI editor should be evaluated on top of these APIs rather than adding
another source format. No browser frontend is implemented here.

## Optional AI authoring

Use `OPENAI_API_KEY` (Workflow also supports its existing volatile token store).
The shared OpenAI client proposes structured data, and the same offline generators
produce the preview. Neither AI command executes generated knowledge or writes it.
Only explicitly selected files and task metadata are sent to the service; inspect
files and prompts for secrets. Workflow includes target and role names, not their
configuration values. The client asks the service not to store the response.

```bash
demo-workflow builtin workflow_generate build kernel -- \
    --prompt 'Propose a kernel build procedure' --context README.md
vigilia specification-generate basics --requirements requirements.md \
    --prompt 'Propose an independent greeting assertion'
```

Unresolved requirements are returned instead of a source plan. The model may still
make mistakes; review every command and expectation. To accept, reproduce the
reviewed values using the offline authoring commands or edit the native source.
The supported proposal forms are explicit shell commands and a literal exact read
or exit-code assertion, not arbitrary plugin source. This does not implement AI
patch review, full semantic retrieval, or approval automation. Offline templates
and validation work without an AI account. Use the existing Git and assurance
processes for independent review and evidence after verification.

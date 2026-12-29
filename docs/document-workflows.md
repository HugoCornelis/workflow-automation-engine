# Executable workflows in technical documents

Technical documents often already contain process knowledge in the form of
shell procedures. Mark selected workflows so that the same source can be read,
inspected, extracted and executed, without duplicating examples in a test script.
`vigilia` can independently verify the outcomes of these procedures. Share the
marked documents in Git with the associated configuration or specification
library. Document workflow tags classify Bash blocks; they do not tag native
plugin operations.

## Marking a workflow

The initial implementation supports UTF-8 Markdown (`.md`, `.markdown`) and
Bash. Use a standalone marker immediately before a top-level Bash fence and
an end marker immediately after it. For example:

````markdown
<!-- workflow: id=prepare tags=tutorial,local -->
```bash
message=hello
```
<!-- workflow: end -->
````

IDs are unique within each document; tags are comma-separated, case-sensitive
and may occur on more than one workflow. IDs and tags use letters, digits,
underscores, dots, hyphens and colons (starting with a letter or digit). The
marker syntax is intentionally strict. Backtick and tilde fences are supported.
A longer unmarked fence can illustrate the marker syntax without becoming an
executable workflow. Only standalone top-level markers are supported; this is
not a general Markdown AST parser. Do not put markers inside HTML blocks,
blockquotes or list items. Every marked body must be a complete Bash fragment.

Here are two real workflows. They are intentionally tiny and can run in a
single temporary shell environment:

<!-- workflow: id=prepare tags=tutorial,local,ci:smoke -->
```bash
message=hello
mkdir -p example
cd example
printf '%s' "$message" > greeting.txt
```
<!-- workflow: end -->

<!-- workflow: id=verify tags=tutorial,local,ci:smoke -->
```bash
test "$(cat greeting.txt)" = "$message"
printf '%s\n' 'document workflow verified'
```
<!-- workflow: end -->

## Operations

Install the repository's existing `automation` configuration (if it is not
already installed) after installing the engine. From the repository root:

```bash
(cd configured-workflows && workflow builtin configuration_install -- --commands --no-bash-completion)
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
automation-workflow --help-workflows
```

Run the following operations from the checkout or a subdirectory. Document
paths are relative to the invocation directory; absolute paths are accepted.
The `--` separates engine options from document-processor options.

```bash
automation-workflow documentation workflow_list docs/document-workflows.md
automation-workflow documentation workflow_tags docs/document-workflows.md
automation-workflow documentation workflow_extract docs/document-workflows.md -- --tags tutorial
automation-workflow documentation workflow_validate docs/document-workflows.md
automation-workflow documentation workflow_execute docs/document-workflows.md -- --tags tutorial --trusted
```

| Operation | Purpose |
| --- | --- |
| `workflow_list` | List IDs, tags, interpreter and inclusive body line ranges. Use `--format json` for structured output. |
| `workflow_tags` | Enumerate tags on the selected workflows; also supports `--format json`. |
| `workflow_extract` | Emit selected Bash bodies, in document order, without executing them. |
| `workflow_validate` | Check the marker grammar throughout the document and Bash syntax of the selected bodies. |
| `workflow_execute` | Validate and execute selected workflows in one Bash process, with explicit `--trusted`. |

With no selector, all marked workflows in the document are selected. Repeat
`--tags` or use a comma-separated list to require **all** tags; repeat `--id`
to select **any** of those IDs. If both selectors are present, both conditions
must hold. For example:

```bash
automation-workflow documentation workflow_list README.md -- --tags tutorial,workflow --format json
automation-workflow documentation workflow_extract README.md -- --id workflow-artifact
```

Selection does not resolve dependencies; a single workflow may rely on state
established by an earlier one. The combined README workflow, for instance,
requires both introductory tutorials. A missing ID, empty selection, malformed
marker, duplicate ID or invalid Bash syntax (for validation/execution) fails
with status 2. Child execution failures propagate their status. The engine's
`--dry-run` previews scheduling and does not execute the processor.

## Execution boundary

Review the complete document and selected code before opting in to execution.
The `--trusted` option is explicit consent to execute ordinary Bash code; tags
are classifications, **not** permissions. Unmarked code fences are ignored.
By default execution uses a temporary working directory and temporary HOME;
these are removed at the end. `--cwd DIRECTORY` selects an existing working
directory instead, allowing changes to persist there. HOME remains temporary.
The shell retains the caller's other environment variables, PATH, operating
system permissions and network access. This is **not a security sandbox**;
use an appropriately isolated disposable environment for untrusted material.
Do not execute unreviewed external or AI-generated documents.

The selected bodies run in document order in one Bash process with `errexit`,
`nounset` and `pipefail`, so variables and working directory changes persist
between blocks. Ordinary shell failure semantics apply, including conditionals
that intentionally handle failures. The generated script preserves source line
numbers; the ERR trap reports the document and line for ordinary unhandled
command failures. Explicit exits and other failures may only report the status.
Syntax checks never source the document or evaluate shell startup hooks.

## Standalone interface and continuous verification

The reusable processor does not depend on the Perl engine. Its equivalent
standalone CLI can be used from tests or scripts, including when `workflow` is
not installed:

```bash
python3 configured-workflows/document-workflows.py list README.md --format json
python3 configured-workflows/document-workflows.py validate README.md --tags tutorial
python3 configured-workflows/document-workflows.py extract README.md --tags tutorial
python3 configured-workflows/document-workflows.py execute docs/document-workflows.md --tags tutorial --trusted
```

The README regression uses this same processor for discovery, validation and
extraction, then sources the extracted script in its own controlled shell to
inspect the resulting native and JUnit evidence. Its expected workflow IDs
are checked separately so a missing block cannot accidentally pass. The generic
processor and adapter are exercised by `ci/tests/test-document-workflows.py`
and the `20_vigilia/17_document_workflows.module.yml` specification. New
formats or interpreters should be added behind the shared parsing/selection
interface, rather than duplicating the Markdown extraction.

# Generate product specification manuals with `vigilia`

`vigilia` can render its specification library as a draft manual without running
the product under test. The native HTML, LaTeX and PDF formatters consume the
same selected definitions as the test executor. This complements the workflow
engine's `builtin manual`, which documents executable process knowledge.

## Author and select publication content

Use module `documentation.purpose` and `documentation.explanation` for narrative
context. Use module, command and assertion descriptions and comments for more
specific explanations. The commands and assertions describe expected behavior;
observed results belong to a separate test report. The optional module-library
introduction (`vigilia/introduction.html` in the default repository layout)
can provide overarching context.

Add a publication tag such as `manual` to a module, command or assertion. Tags
are metadata, not a separate copy of the specification. Share the specification
library and its reference artifacts in Git; generate audience-specific views
(for example, `manual AND audience:user` or `manual AND audience:developer`)
from the same revision instead of maintaining parallel documentation trees.
Keep appropriate CI tags on the same definitions: the legacy `--tags` selector narrows on explicitly
tagged children, while `--tag-query` evaluates effective inherited tags. See
[Boolean tag queries](tag-query.md). For example, from a trusted project with
manual-tagged definitions:

```bash
vigilia --tag-query 'manual' --show-command-tests --reporting-directory manual-selection
vigilia --tag-query 'manual' --output-html --output-concise manual --reporting-directory manual-inspection
vigilia --tag-query 'manual' --output-latex --output-concise manual --reporting-directory manual-latex
vigilia --tag-query 'manual' --output-pdf --output-concise manual --reporting-directory manual-pdf
```

For multiple publications from the same authoritative product knowledge base,
assign the relevant audience and subject tags to the shared specifications.
For example, the following commands generate distinct LaTeX publications from
one checkout (use fresh directories and tags present in your own library):

```bash
vigilia --tag-query 'manual AND audience:user' --output-latex --output-concise manual --reporting-directory publications/user
vigilia --tag-query 'manual AND audience:developer' --output-latex --output-concise extended --reporting-directory publications/developer
vigilia --tag-query 'manual AND security' --output-latex --output-concise extended --reporting-directory publications/security
vigilia --tag-query 'manual AND installation' --output-latex --output-concise manual --reporting-directory publications/installation
vigilia --tag-query 'manual AND acceptance' --output-latex --output-concise manual --reporting-directory publications/acceptance
```

The same assertion may appear in several publications and in regression tests;
its definition is maintained once. These example tags are project conventions,
not reserved keywords. For HTML, use separate trusted configurations with
distinct `html_output_directory` values for the same specification library,
or explicitly override the directory with `--html-output-directory`. The
`automation-workflow documentation publication_specifications` operation
uses a fresh destination and a separate temporary inspection report; see the
[publication workflow reference](vigilia-processing-publication.md#publication-through-automation-workflow-d7a). Publication
selection is not access control.

Without a tag filter, generation covers the eligible unfiltered library. The
HTML formatter writes an index and module pages under `html_output_directory`
(default `./vigilia/html`, overridable by `--html-output-directory`); LaTeX
and PDF use `--reporting-directory`. Explicit reporting-directory options
also take precedence over a configured default. After HTML
generation, `vigilia` prints the index path and a shell-quoted `xdg-open` command.
The index counts selected assertions, not runtime test results. Use separate
fresh output directories when publishing different selections to avoid stale
pages. Use `--output-content-line-limit 0` when publishing complete command
help text (the default content limit is ten lines). Literal output alternatives
are rendered individually; the companion help specifications accept the known
Python `argparse` formatting variants without changing the expected options or
descriptions. PDF generation needs `pdflatex`, the relevant packages and logo assets;
check that the PDF was actually produced. The repository's `make vigilia-html`
and `make html-upload-prepare` targets provide existing HTML publication paths.

The [specification tutorial](tutorials/vigilia-specification-development.md)
creates and tests a small specification library and extracts a manual for its
interactive protocol. It uses the actual tagged Markdown example, not a second
copy of the product specification.

## Interpret the rendered assertions

HTML and LaTeX use the same semantic representation of selected command tests;
PDF uses the LaTeX formatter. The declared input, output matching method and
exit status are shown separately, including zero and empty values. A literal
`read` matches output in the ongoing interaction, whereas `read.exact` describes
complete remaining output. Regular expression patterns and literal alternatives
are identified explicitly; more general Expect argument arrays are displayed
as ordered data rather than interpreted as a single regular expression.

For example, the following assertion describes both a pattern and a required
nonzero exit status:

```yaml
- description: Reject an invalid argument
  read: ['-re', 'error [0-9]+']
  exit_code: 7
  timeout: 5
```

The manual labels the regular expression, required exit status `7` and declared
five-second timeout individually. A declared timeout is an execution wait
setting, not a measured performance result; runtime defaults and the invocation's
`--timeout-multiplier` may affect the actual wait. Declared whitespace and
numerical comparison settings are shown without claiming to resolve inherited
comparison policy. Requirement identifiers and the traversal context path are
also shown; the path describes the selected specification, not a durable
requirement identifier.

For artifact comparisons the manual lists the application output filename and
either its reference filename or inline expected contents. Reference files are
not opened or copied into the manual. Shell-generated expectations, external
tester commands and conversion definitions are described rather than executed.
Conversion definitions are shown as structured data. Explicit derivation and
artifact rendering are related but separate operations: a reference may be
processed for an expected-behavior publication, and observed data or comparison
residuals may be rendered for diagnosis. Neither changes the authoritative
specification or constitutes a new product execution. See the
[processing pipeline architecture and roadmap](vigilia-processing-pipelines.md)
for the processing model. For already derived reference and observed artifacts,
use the read-only [processing publisher](vigilia-processing-publication.md).
Run `--show-domains` with the same selectors and a separate reporting directory
to obtain its `processing-selection.json`, then pass that file to
`vigilia-publish-processing --selection`. This pairs a semantic specification
manual with a separately generated artifact publication by selected case identity;
it does not execute processing during manual generation.
Structured object-method calls and unusual clauses are presented as data for
review. Use `--output-content-line-limit 0` for unabridged payload text; declared
metadata is not truncated. Control characters (except tabs and newlines) are
shown as byte escapes; the LaTeX Verbatim closing delimiter is also displayed
with an escaped backslash. This is a readable presentation, not a round-trip
serialization of binary values.

## Publication is not execution evidence

A generated manual is a description of selected expected behavior, not proof
that the product exhibits it. The native report's `executed_totals.command_test`
is zero for documentation generation. Verify the same source revision with a
separate runtime invocation and retain the independent JUnit and native evidence.
See [report counters](vigilia-report-counters.md) and [report tools](vigilia-report-tools.md).

The formatters are documentation generators, not complete formal specification
serializers. Review inherited settings, harness behavior, custom executable
specifications and derived figures before publication; do not infer that every
execution detail is reproduced by the manual. Publication selection is not a
security boundary. Review sensitive material before publishing or sending it
to an external AI service. Inspection avoids running tested commands, external
testers and live conversion verification, but Perl configurations and `.t`
specification files are trusted executable sources. Optional figure generation
can also invoke figure extensions; review those before enabling it.

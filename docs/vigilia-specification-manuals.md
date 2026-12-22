# Generate product specification manuals with Vigilia

Vigilia can render its specification library as a draft manual without running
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
or retain each generated tree before generating the next view. Publication
selection is not access control.

Without a tag filter, generation covers the eligible unfiltered library. The
HTML formatter writes an index and module pages under `html_output_directory`
(default `./vigilia/html`); LaTeX and PDF use `--reporting-directory`. After HTML
generation, Vigilia prints the index path and a shell-quoted `xdg-open` command.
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

## Publication is not execution evidence

A generated manual is a description of selected expected behavior, not proof
that the product exhibits it. The native report's `executed_totals.command_test`
is zero for documentation generation. Verify the same source revision with a
separate runtime invocation and retain the independent JUnit and native evidence.
See [report counters](vigilia-report-counters.md) and [report tools](vigilia-report-tools.md).

The current formatters are draft documentation generators, not complete formal
specification serializers: in particular, structured read clauses and expected
exit statuses need a dedicated review of their presentation. Do not infer that
all assertion details are rendered faithfully merely because a document was
produced. Review the document and select public material before publishing or
sending it to an external AI service. Inspection avoids running tested commands,
but Perl configurations and `.t` specification files are trusted executable
sources and must still be reviewed before loading.

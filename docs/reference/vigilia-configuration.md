# `vigilia` configuration reference

[Specifications](vigilia-specifications.md) · [Basic guide](../user-guide/vigilia.md)

The normal `vigilia.config` is trusted Perl source returning a hash. Use
`vigilia configuration-create --help` for scaffolding. Inspect any project's
configuration before loading it; inspection is not sandboxed. The
[repository configuration](../../vigilia.config) and
[signal example](../../examples/signal-processing/vigilia.config) are complete
examples.

```perl
return {
    core_directory => './',
    description => 'Example verification',
    package => {name => 'example', version => 'demo'},
    html_output_directory => './manual-html',
    reporting_directory => './report-example',
};
```

| Key | Purpose |
| --- | --- |
| `core_directory` | Core project directory; local examples use './' |
| `description` | Project specification/report description |
| `package.name`, `package.version` | Project identity |
| `tests_directory` | Library root; default ./vigilia/specifications |
| `environment_settings` | Project environment settings used in execution |
| `html_output_directory` | Specification HTML destination; default ./vigilia/html |
| `reporting_directory` | Native report destination; default ./report_PACKAGE |
| `specification_dump_directory` | Dump destination; default /tmp |
| `introduction_filename` | Introduction used by documentation; default vigilia/introduction.html with default library |
| `numerical_compare` | Configuration-level numerical comparison setting |

Relative paths in examples are used from the project working directory.
`--config-filename` selects configuration. Explicit `--reporting-directory`
and `--html-output-directory` override project defaults. Use a new distinct
directory for each operation and preserve sealed evidence. Override-driven
verification requires a new report directory. Put global options before
subcommands such as `derive`. Do not put credentials in the specification
or copy private environment values into a publication.

See [module formats](../vigilia-test-module-file-formats.md),
[selection](../tag-query.md), [report metadata](../vigilia-run-metadata.md),
[report counters](../vigilia-report-counters.md), [Docker harness configuration](../vigilia-docker-preparation.md)
and [processing declarations](../../CONVERSIONS.md).

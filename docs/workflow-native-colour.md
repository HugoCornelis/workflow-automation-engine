# Native workflow colour coding: design and requirements

The engine shall retain project-local `conf.<project>-workflow` and
`conf.<project>-configuration` files, without installing them in system grc
directories or requiring grc at runtime, build time or test time. Existing
project discovery is authoritative. Missing files are normal; invalid rules
are diagnosed and skipped. A validation operation reports configuration errors.

The supported presentation-only grammar is `regexp`, `colours` and `count`
(`once` or `more`, default `more` as in grcat), with ordered rules, capture groups, overlapping matches,
comments and separators. Arbitrary code, output modification and shell
execution directives are not supported. Use native Perl regexes, with executable
regex constructs forbidden. Compile once per invocation.

`--color=auto|always|never` and `--no-color` select the policy. Explicit
always/never override nonempty `WORKFLOW_NO_COLOR` and `NO_COLOR`; auto checks
those variables, `TERM=dumb`, and each output descriptor's terminal status.
Regression tests set WORKFLOW_NO_COLOR without changing Vigilia's generic
behaviour. Bash completion, exports, structured dumps and internal data are
not presentation surfaces, even when colour is forced.

Apply highlighting only at human-facing output boundaries; do not modify
operation results, capture buffers, exports, logs or assurance evidence.
Removing introduced SGR escapes must recover the original text. Existing
control sequences are passed through. Do not buffer whole running commands.
Keep execution, signals, status, stdin and stream separation intact; where
interception would change terminal or background semantics, bypass it.
Direct system/PTY commands retain their terminal by default; a caller may
explicitly opt in to pipe-safe subprocess presentation for noninteractive,
foreground commands. Previously captured streams can be highlighted at their
presentation boundary. Partial lines must be flushed at EOF; bounded buffering
and prompt/progress handling take priority over matching across flushes.

Keep the parser and renderer in one internal package. Configuration browsers
should reuse that package through engine dispatch, retaining plain legacy
invocation for projects not yet migrated. Detect obsolete installed aliases
without modifying unrelated user or system configuration. Legacy installation
flags are accepted as no-ops during migration. Preserve project-local files
through create, install and rename. Test parser, policy, output invariance,
streaming, discovery, migration, completion and execution with no grc installed.

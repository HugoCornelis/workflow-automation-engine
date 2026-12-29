# Contributing

Contributions to `workflow` and `vigilia` are welcome. Unless you explicitly
state otherwise, any contribution intentionally submitted for inclusion in
the work by you shall be licensed as in [license.txt](license.txt).
See also the [extension-plugin license permission](license-exceptions.txt).

Work from a current checkout, make focused commits, and submit a GitHub pull
request or GitLab merge request describing the motivation, changes and tests.
New features and bug fixes should include unit and/or integration tests that
exercise the behavior, including relevant failure cases. Keep user-facing
help and documentation consistent with changes to the implementation.

Follow the [installation guide](docs/installation.md) and the
[CI validation guide](ci/README.md) to select appropriate local tests. The full
suite needs a disposable environment. Include the relevant test results with
the proposed change, and do not include credentials or sensitive execution
artifacts. Report security issues privately as described in [SECURITY.md](SECURITY.md).


## Documentation maintenance

Refer to the executables and their tool-specific interfaces as `workflow` and
`vigilia`, in lowercase inline code even at the beginning of a sentence or
heading. Use ordinary prose for the noun workflow (a procedure) and its plural
workflows. For example, “Use `workflow` to execute a workflow, then use
`vigilia` to verify its product.” Apply the same convention in link labels and
use the equivalent inline-literal markup in other documentation formats. Keep
command examples, literal output, paths, identifiers and project names faithful
to their actual spelling.

Keep user guides, examples, help strings and reference material synchronized
with the implementation. For the offline validation commands, builtin manual
regeneration, native exercises and actual source archive checks, follow the
[documentation release checklist](docs/design/documentation-release-checklist.md).

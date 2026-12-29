# Python `workflow` plugins and Inline::Python cache invalidation

`workflow` generates a Perl wrapper for each configured Python command file and
uses `Inline::Python` to bind Python functions as `Command::` operations. The
persistent `*-commands-data/cache/_Inline` directory is managed by Inline.

## Why a plugin edit could previously be ignored

The error-reporting change in `bin/workflow` (`dc75528`, December 2026) moved
plugin source out of the generated Inline Python block so exceptions could
refer to the original Python filename and line number. The generated source
contained `_workflow_load_plugin('/absolute/path/plugin.py')`, independent of
the file's contents. Because Inline fingerprints *its own source* (not files
opened dynamically by that source), it could reuse older Perl bindings after
the plugin gained or renamed operations. Deleting `_Inline` happened to force
a rebind but unnecessarily invalidated unrelated plugins.

## Cache identity and execution consistency

The loader call now includes the SHA-256 of the Python plugin's raw bytes:

```python
_workflow_load_plugin('/absolute/path/plugin.py', '<source SHA-256>')
```

This call is part of the Inline Python block, so a change to the plugin changes
Inline's source fingerprint, including for changes that do not alter file size
or modification time. The loader reads the plugin as bytes, verifies the
expected digest, decodes UTF-8, and compiles with the original absolute path,
preserving useful tracebacks. A file changed between fingerprinting and loading
is rejected instead of silently executing a different version.

`py_compile` remains a separate syntax preflight. It is not a cache validity
check and does not participate in Inline's cache identity.

## Regression coverage

Run:

```sh
python3 ci/tests/test-workflow-python-cache.py
```

The offline cases validate the *production* Perl fingerprint helper and the
Python loader's verification. Where application Perl dependencies are
installed, an integration case constructs a disposable `workflow` project, first
loads one operation, then replaces it with another, and verifies the new binding
and dispatch **without deleting the existing `_Inline` cache**. The fixture
uses `print_to_stdout()` for its observable output: this is the `workflow`
engine's Python-to-Perl stdout API, whereas Python's built-in `print()` in an
embedded Inline interpreter need not appear on the `workflow` process's stdout.

The shared CI runner includes this as `workflow-python-cache-regression`.

## Scope

The digest covers each configured Python command file. It does not recursively
fingerprint Python packages imported by that plugin, dynamic external files,
or arbitrary dependencies; those follow their own import/cache semantics.
When an environment reuses an obsolete **installed `workflow` executable or
configuration**, updating that installation is still necessary. In particular,
a correct plugin fingerprint cannot repair an outdated installed engine.

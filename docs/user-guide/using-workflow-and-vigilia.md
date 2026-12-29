# Using `workflow` and `vigilia` together

[Documentation](../README.md) · [`workflow` user guide](workflow.md) ·
[`vigilia` user guide](vigilia.md)

`workflow` describes **how** to produce or operate something. `vigilia` describes
**what** behavior is expected. Keeping those answers separate lets a change in
the procedure be detected rather than silently changing the expectation.

Install both engines as described in the [installation guide](../installation.md).
Run the marked blocks in a fresh empty directory with a unique project name
(the example uses `wv-basic-combined`), or run the entire document with the
[trusted disposable document runner](../document-workflows.md#operations).

For a generator-first approach, see [native knowledge authoring](knowledge-authoring.md).
The examples below deliberately expose the source format.

## 1. Capture the process

<!-- workflow: id=process tags=tutorial,local,ci:smoke,ci:regression -->
```bash
workflow builtin project_start wv-basic-combined
workflow builtin configuration_install -- --commands --no-bash-completion \
    --engine-path "$(command -v workflow)"
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
cat > wv-basic-combined-commands-data/examples_sh/sh_single_command.sh <<'SH'
#!/bin/sh
printf '%s' 'hello from workflow' > greeting.txt
# help: Produce the greeting artifact.
SH
wv-basic-combined-workflow examples_sh sh_single_command --dry-run
test ! -e greeting.txt
wv-basic-combined-workflow examples_sh sh_single_command
```
<!-- workflow: end -->

The operation's help documents the process. The artifact is its product,
not its specification.

## 2. Capture and verify the product requirement

<!-- workflow: id=product tags=tutorial,local,ci:smoke,ci:regression -->
```bash
mkdir -p vigilia/specifications
cat > vigilia.config <<'PERL'
return {
    core_directory => './',
    description => 'Combined greeting project',
    package => {name => 'greeting', version => 'demo'},
};
PERL
cat > vigilia/specifications/greeting.module.yml <<'YAML'
---
name: greeting.module.yml
description: Greeting product verification
command_definitions:
  - description: Read greeting
    command: /bin/cat
    arguments: [greeting.txt]
    command_tests:
      - description: Required greeting and successful termination
        read: {exact: hello from workflow}
        exit_code: 0
        timeout: 5
YAML
vigilia --console-type linear --output-xml-junit --reporting-directory report-pass
```
<!-- workflow: end -->

The product specification is independent of the shell implementation.
The native report and JUnit XML retain the result of the check.

## 3. Investigate and recover

<!-- workflow: id=recovery tags=tutorial,local,ci:smoke,ci:regression -->
```bash
printf '%s' unexpected > greeting.txt
if vigilia --console-type linear --output-xml-junit --reporting-directory report-fail; then
    echo 'Unexpected success' >&2
    false
else
    test "$?" -eq 1
fi
wv-basic-combined-workflow examples_sh sh_single_command
vigilia --console-type linear --output-xml-junit --reporting-directory report-recovered
vigilia-validate-junit report-fail/junit.xml
vigilia-validate-run-metadata report-recovered/run.json
```
<!-- workflow: end -->

Compare the three reports. The failed run still exists after recovery. The
process regenerated the correct artifact; the original requirement did not
change. Validating JUnit structure does not turn a recorded mismatch into
a success. Retain the source configuration and specification in Git; keep
reports, generated manuals and private credentials outside shared source
unless the project explicitly chooses controlled evidence storage.

## Next steps

- Generate separate process and product manuals using the two beginner guides.
- Develop [a complete C-based example](../tutorials/integrated-engineering-example.md)
  including integrity sealing and recovery.
- Run the [integrated engineering demonstration](../demos/README.md).
- Use [engineering and CI guidance](../engineering/README.md) for controlled
  evidence and quality gates.

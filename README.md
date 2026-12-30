![workflow and vigilia logos](logos/cables-bw-final-comp-1-shrunk-cropped-reduced-bottom-640x170.png)

# `workflow` & `vigilia`

`workflow` captures **process knowledge** in executable workflows, making engineering and operational procedures discoverable, reusable and reproducible across local and remote execution environments.
`vigilia` captures **product knowledge** in executable test specifications that document and verify the expected behavior of software and hardware systems.
Together, they provide executable engineering knowledge bases that can be shared as Git repositories, reviewed and evolved collaboratively, and developed, queried and extended with AI assistance without requiring AI for execution or verification.

**New to the tools?** Start with the [recommended learning paths](docs/README.md#choose-a-learning-path), the [`workflow` user guide](docs/user-guide/workflow.md) or the [`vigilia` user guide](docs/user-guide/vigilia.md).

## Applications

- **Engineering process automation:** Standardize and reuse build, deployment, debugging and maintenance procedures across projects.
- **Portable executable procedures:** Export supported resolved workflows as standalone Bash scripts with [`--export-sh`](docs/user-guide/workflow.md#export-a-procedure-as-bash), for independent execution, inspection and review without the workflow engine at the destination.
- **Executable documentation:** Generate project manuals from `workflow` help and audience-specific product manuals from tagged test specifications, keeping a single source of truth for expected behavior.
- **Software and hardware verification:** Describe expected behavior and perform functional, integration and regression tests, including interactive command-line tests.
- **Derived and graphical verification:** Transform expected and observed artifacts, compare derived representations numerically or textually, and generate graphical views (for example, CPU timelines). [Declarative processing pipelines](docs/reference/vigilia-processing.md) support sequential and branching derivations, typed parameters and indexed references.
- **Interactive engineering documentation:** Publish validated, portable evidence with figures, tables, multimedia and browser-local views. Explore independent parameter sweeps and retained collections, compare recorded numerical results and explicitly request reviewed local experiments. [Publication and experimentation reference](docs/reference/vigilia-publication.md).
- **Continuous integration and delivery:** Orchestrate engineering operations and integrate verification, structured reporting and failure analysis into CI/CD pipelines.
- **Embedded systems engineering:** Integrate kernel, firmware, Yocto and Buildroot tooling, emulators and target systems.
- **Infrastructure and device fleets:** Coordinate operations and system integration across hosts, containers, services and devices.
- **Safety-critical engineering:** Support requirements traceability, reproducible verification and reviewable evidence (not a claim of tool qualification or certification).
- **Software supply chain management:** Integrate software inventories, SBOM processing and security analysis into engineering workflows.
- **AI-assisted engineering:** Draft and explore workflows and specifications, query documentation and investigate engineering results.
- **Education and knowledge transfer:** Teach engineering procedures and expected product behavior through reusable, executable examples.

See [application examples and design principles](docs/applications.md) for more context.

## Installation

The primary platform is Linux. The example below uses Ubuntu/Debian and the default `/usr/local` installation prefix; project-specific `workflow` launchers currently link to `/usr/local/bin/workflow`.

```bash
git clone https://github.com/neurospaces-development/workflow-vigilia.git
cd workflow-vigilia
```

You can alternatively clone the GitLab mirror at `https://gitlab.com/neurospaces-development/workflow-vigilia.git`.
Install the [Ubuntu/Debian prerequisites](docs/installation.md), then build and install:

```bash
./autogen.sh
./configure
make
sudo make install
workflow --help
vigilia --help
```

To run the repository-specific tutorial, demonstration and CI workflows, also [install the automation configuration](docs/installation.md#install-the-repository-automation-configuration).

No Docker daemon, remote host or AI account is needed for the following local tutorials. For optional dependencies, other distributions and safe regression testing, see the [installation guide](docs/installation.md).

## Start with native authoring

After installation, start with the [executable authoring tutorial](docs/tutorials/knowledge-authoring.md),
then follow the [executable knowledge authoring guide](docs/user-guide/knowledge-authoring.md)
for template discovery, source previews and validation. Native authoring
creates ordinary Python, Perl, shell and YAML sources that you can inspect
and share; AI is optional. The [knowledge lifecycle](docs/executable-knowledge-lifecycle.md)
explains the independent review and verification steps. The introductory
examples below also expose the underlying source language directly.

## Getting started with `workflow`

A **target** groups related operations, an **operation** defines a procedure, and a **role** describes the context in which commands execute. A project configuration brings them together and exposes a project-specific command-line interface, including help and Bash completion.

Run the following examples in Bash as a regular user after installing both tools. Use a fresh temporary directory and a project name that is not already installed in your account (the tutorial uses `wv-greeting-demo`). Keep the same shell for the combined tutorial.

<!-- workflow: id=workflow-setup tags=tutorial,workflow,local,ci:smoke,ci:regression -->
```bash
demo_root=$(mktemp -d)
mkdir "$demo_root/workflow-demo"
cd "$demo_root/workflow-demo"
workflow builtin project_start wv-greeting-demo
workflow builtin configuration_install -- --commands --no-bash-completion
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
wv-greeting-demo-workflow --help-targets
wv-greeting-demo-workflow --help-workflows
wv-greeting-demo-workflow examples_sh sh_single_command --dry-run
wv-greeting-demo-workflow examples_sh sh_single_command
```
<!-- workflow: end -->

The last command prints `an example of the invocation of a single command`. Dry-run mode previews the operation instead of executing it. Use `--interactions` to inspect the scheduled commands and execution roles; the generated `wv-greeting-demo-configuration-data/roles.yml` contains examples of local, SSH, Docker and `tmux` roles. The remote examples are not needed here.

Now replace the generated shell operation with your own procedure. It produces a small artifact, `greeting.txt`, in the current directory and describes its purpose in a source comment:

<!-- workflow: id=workflow-artifact tags=tutorial,workflow,local,ci:smoke,ci:regression -->
```bash
cat > wv-greeting-demo-commands-data/examples_sh/sh_single_command.sh <<'SH'
#!/bin/sh
printf '%s' 'hello from workflow' > greeting.txt
# help: Generate the greeting artifact in the current directory.
SH
wv-greeting-demo-workflow examples_sh sh_single_command --dry-run
test ! -e greeting.txt  # A preview must not produce the artifact.
wv-greeting-demo-workflow examples_sh sh_single_command
cat greeting.txt
```
<!-- workflow: end -->

The artifact contains `hello from workflow`. The procedure and its description now live in the project configuration rather than in a developer's shell history. File-based shell operations are discoverable by filename; a `# help:` comment alone does not provide native `--help` or a generated operation manual entry. Share the source configuration as a Git repository, either alongside the product or independently; add other targets, operations and roles as needed. For further exploration, use `wv-greeting-demo-workflow --help-workflows`, the generated project README and the [builtin command manual](workflow-engine-manual-builtin.pdf).

## Getting started with `vigilia`

A test library contains modules, command definitions and command tests. A module describes an aspect of the product; a command exercises it, and its tests define the expected behavior.

Create a separate local test project (this example also works independently of the preceding tutorial). A minimal `vigilia.config` locates the specification library and identifies the project. The following standalone YAML module specifies both the exact content of a file and the exit status of the command that reads it.

<!-- workflow: id=vigilia-setup tags=tutorial,vigilia,local,ci:smoke,ci:regression -->
```bash
vigilia_demo=$(mktemp -d)
cd "$vigilia_demo"
mkdir -p vigilia/specifications
cat > vigilia.config <<'PERL'
return {
    core_directory => './',
    description => 'Greeting verification example',
    package => { name => 'greeting', version => 'demo' },
};
PERL
cat > vigilia/specifications/greeting.module.yml <<'YAML'
---
name: greeting.module.yml
description: Greeting artifact verification
command_definitions:
  - description: Read the greeting artifact
    command: /bin/cat
    arguments:
      - greeting.txt
    command_tests:
      - description: The greeting has the required content
        read:
          exact: hello from workflow
        exit_code: 0
        timeout: 5
YAML
printf '%s' 'hello from workflow' > greeting.txt
vigilia --show-command-tests --reporting-directory report-inspection
vigilia --console-type linear --output-xml-junit --reporting-directory report-pass
```
<!-- workflow: end -->

Inspection lists the specification without executing the tested command. The second invocation executes one command test, which should pass, and writes `report-pass/report.yml`, `report-pass/results.jsonl` and `report-pass/junit.xml`. The output and exit-code checks belong to the same test case.

To see how a regression is detected, change the product rather than the specification and run the test again in a separate report directory:

<!-- workflow: id=vigilia-regression tags=tutorial,vigilia,local,ci:smoke,ci:regression -->
```bash
printf '%s' 'unexpected greeting' > greeting.txt
if vigilia --console-type linear --output-xml-junit --reporting-directory report-fail; then
    echo 'Unexpected success' >&2
    false
else
    test "$?" -eq 1
fi
```
<!-- workflow: end -->

The test should now fail with a nonzero exit status; inspect `report-fail/report.yml` and the diagnostic files in `report-fail/`. The same specification documents the expected behavior regardless of the actual result. For larger projects, use [module formats](docs/vigilia-test-module-file-formats.md), [tag queries](docs/tag-query.md), [test prerequisites](docs/test-specification-prerequisites.md) and [structured reporting](docs/vigilia-junit.md).

## Using both tools together

A workflow describes **how** to produce or operate a system; a test specification describes **what** the system must do. Connect the two tutorials by copying the product specification into the `workflow` project and letting the workflow regenerate the artifact before verification.

<!-- workflow: id=combined-recovery tags=tutorial,combined,local,ci:smoke,ci:regression -->
```bash
cd "$demo_root/workflow-demo"
cp "$vigilia_demo/vigilia.config" .
cp -r "$vigilia_demo/vigilia" .
printf '%s' 'unexpected greeting' > greeting.txt
wv-greeting-demo-workflow examples_sh sh_single_command
vigilia --console-type linear --output-xml-junit --reporting-directory report-combined
```
<!-- workflow: end -->

The combined run should pass: the process replaces the stale artifact and the independent product specification verifies it. In a real project, this same separation can be applied to building a kernel, deploying firmware or configuring a device fleet and verifying the resulting system. Preserve the configurations, specifications and relevant execution evidence in their appropriate version-controlled or controlled storage locations. The examples leave the two temporary directories and project launcher links available for further exploration; when finished, remove only the tutorial directories and the corresponding `wv-greeting-demo-*` links from your user bin directory.

## Explore the technical capabilities

Already comfortable with the introductory examples? Start with a short technical teaser, then follow a programming tutorial to implement your own extensions. The [technical tutorial index](docs/tutorials/README.md) explains how to execute the marked examples in disposable local projects.

- **[`workflow` extension programming](docs/tutorials/workflow-extension-programming.md)** — Extend the engine using Python, Perl and shell, with arguments, integrated help and completion.
- **[`workflow` execution and composition](docs/tutorials/workflow-execution-and-composition.md)** — Compose reusable procedures, inspect execution roles and discover builtin packages, exports and the local execution lifecycle.
- **[`vigilia` specification development](docs/tutorials/vigilia-specification-development.md)** — Specify exact output, regex patterns, interactive behavior, artifacts and exit status; select and report tests.
- **[Executable technical documentation](docs/document-workflows.md)** — Embed named and tagged executable workflows in conventional documentation.
- **[AI-assisted engineering](docs/tutorials/ai-assisted-engineering.md)** — Develop and query process and product knowledge, and independently verify proposed changes.
- **[Integrated engineering example](docs/tutorials/integrated-engineering-example.md)** — Build a small C application, verify behavior, diagnose a regression and seal recovered evidence.
- **[CPU scheduling verification](docs/tutorials/cpu-scheduling-verification.md)** — Normalize synthetic scheduler gaps, separate quantization from tolerance, and publish expected and observed timelines.
- **[Signal-processing verification](docs/tutorials/signal-processing-verification.md)** — Verify waveform and spectrum, statistical and histogram representations; inspect residuals in an interactive dossier.
- **[Statistical verification](docs/tutorials/statistical-verification.md)** — Filter volatile metadata, characterize latency distributions and publish statistical comparison diagnostics.

Launch the three processing exercises using the [named tutorial workflows](docs/tutorials/README.md#launch-the-processing-tutorials-with-automation-workflow), with retained results, stage selection and optional browser opening.

The [demonstration catalog](docs/demos/README.md) provides self-contained
engineering and publication demonstrations through the automation configuration:

```bash
automation-workflow demo signal_sweep -- --trusted --show
automation-workflow demo retained_collection -- --trusted --show
automation-workflow builtin manual demo
```

Review the corresponding procedure first. The sweep demonstration prepares
its own indexed references, executes passing and intentionally failing sweeps
and retains both validated interactive publications in a fresh workspace. The retained-collection demonstration connects independent runs, pinned query snapshots, numerical comparisons and optional local exploration. Portable HTML never starts an application; an explicitly provisioned, trusted loopback service can prepare and authorize reviewed local requests and retain new evidence in separate collection epochs. See the [demonstration catalog](docs/demos/README.md) for the trust boundaries.


Each tutorial links to reference material and existing implementations for deeper exploration. The marked local examples are continuously verified in the smoke and regression profiles; optional remote, container and live AI examples are not executed by those tutorials.

## Create your own executable knowledge

The [knowledge authoring guide](docs/user-guide/knowledge-authoring.md) explains
native generators, previews, templates, interactive authoring and validation.
Use an existing project target or a configured `vigilia` library to begin:

```bash
wv-greeting-demo-workflow builtin workflow_templates
wv-greeting-demo-workflow builtin workflow_add examples_sh readiness -- \
    --command 'printf ready' --description 'Report readiness' --preview
vigilia module-create basics 'Basic behaviour'
vigilia command-add basics --command 'printf ready' --description 'Reports readiness' \
    --expect-exact ready --expect-exit-code 0 --preview
```

Run the `workflow` example in the configured `workflow` project and the `vigilia`
example in the configured test project from the preceding exercises. Choose
unused names. `module-create` writes a file-structured module by default;
`--standalone` explicitly selects a single `.module.yml` instead. The add
commands preview proposed source changes with `--preview`; remove that option
only after review. Use `builtin workflow_validate` and `vigilia specification-validate`
to check generated native sources before running them. No AI account is needed.

## AI-assisted engineering

AI can help develop process knowledge (`workflow` configurations and help), develop product knowledge (test specifications), query those knowledge bases and explain verification results. Generated artifacts are proposals: review them, inspect workflows with dry-run or interactions, and verify them before relying on them. Execution and assertion outcomes do not depend on a model's assessment.

Native `workflow_generate` and `vigilia specification-generate` offer optional
AI-assisted authoring. They propose source changes from a prompt and selected
context (including independent requirements for `vigilia`); they do not write or
execute the proposal. See the [authoring guide](docs/user-guide/knowledge-authoring.md#optional-ai-authoring)
for examples and acceptance boundaries.

The implemented `workflow` builtins also offer two PDF-based query paths:

```bash
# Generate and query the current project's manual (requires PDF tooling).
wv-greeting-demo-workflow builtin ai_query "What operations are available in this project?"

# Query an existing PDF; run from the repository root for this example.
workflow builtin ai_document_query workflow-engine-manual-builtin.pdf \
    "Explain the relationship between targets, operations and roles."
```

These optional examples make external API requests; configure `OPENAI_API_KEY` securely or use the supported token configuration. Review the documents for secrets, proprietary information and personal data before upload. For product knowledge, a `vigilia`-generated PDF manual can likewise be queried using `ai_document_query`; use the specifications themselves as the authoritative source when drafting new tests. The PDF query builtins query documents, not arbitrary repositories. Neither the query nor the authoring commands automatically install generated configurations or tests.

See [AI queries and proposed extensions](docs/workflow-ai-queries-and-builtins.md) for further examples, credential options and the distinction between implemented commands and design proposals.

## Documentation and examples

| Topic | Resources |
| --- | --- |
| Executable knowledge authoring | [Authoring guide](docs/user-guide/knowledge-authoring.md) |
| Executable documents | [Tagged document workflows](docs/document-workflows.md) |
| Technical reference | [Reference index](docs/reference/README.md), [`workflow` programming](docs/reference/workflow-programming.md), [`vigilia` specification language](docs/reference/vigilia-specifications.md) |
| `workflow` configuration | [Builtin manual](workflow-engine-manual-builtin.pdf), [example configuration](vigilia/specifications/workflow-configurations/feature-testing/README.md), [native colour coding](docs/workflow-native-colour.md) |
| `vigilia` specifications | [Module formats](docs/vigilia-test-module-file-formats.md), [tag queries](docs/tag-query.md), [specification manuals](docs/vigilia-specification-manuals.md), [test library](vigilia/specifications/) |
| Derivation and comparison | [Current conversion interface](CONVERSIONS.md), [processing architecture and roadmap](docs/vigilia-processing-pipelines.md), [processing provenance](CONVERSIONS.md#processing-provenance-and-retention-d6), [reusable processing utilities](docs/vigilia-processing-utilities.md), [retained artifact publication, multimedia and interactive views](docs/vigilia-processing-publication.md), [CPU timeline example](docs/cpu_trace_2_timeline.md) |
| Reports and evidence | [Independent report tools](docs/vigilia-report-tools.md), [JUnit and native results](docs/vigilia-junit.md), [run metadata](docs/vigilia-run-metadata.md), [requirements traceability](docs/vigilia-requirements-trace.md), [evidence integrity](docs/vigilia-evidence-integrity.md), [assurance policy](docs/vigilia-assurance-policy.md) |
| CI/CD | [CI profiles and local validation](ci/README.md), [architecture](docs/ci-cd-architecture.md), [artifact retrieval and report analysis](ci/ARTIFACTS.md), [execution metadata](ci/EXECUTION.md) |
| Engineering and design | [Engineering documentation](docs/engineering/README.md), [design records](docs/design/README.md) |
| Containers | [`vigilia` Docker preparation](docs/vigilia-docker-preparation.md) |

## Project status and contributing

The current source version is `0.1.0-alpha` (see [configure.ac](configure.ac)). The local tutorial commands are covered by a [smoke/regression test](vigilia/specifications/20_vigilia/16_readme_tutorials.module.yml) that extracts the actual README examples. GitHub Actions and GitLab CI use a shared verification harness; the [CI guide](ci/README.md) explains the smoke, regression and full profiles and their isolation requirements. Consult the CI results for the revision you intend to use rather than treating a badge or an earlier successful run as proof of the current revision.

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development and test workflow, and [SECURITY.md](SECURITY.md) for supported versions and private vulnerability reporting.

## License

`workflow` and `vigilia` are licensed under the [GNU Affero General Public License v3 or later](license.txt), with an [additional permission for extension plugins](license-exceptions.txt) that use only the published extension interface.

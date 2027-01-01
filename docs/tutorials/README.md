# Technical tutorials

These pages are for engineers who have completed the [first examples](../../README.md#getting-started-with-workflow) and want to discover what they can program with the tools. Each page opens with a short teaser (a few minutes), then walks through an extension or specification. Follow the reference links when you need more depth.

| Tutorial | Technical surface | Local exercise |
| --- | --- | --- |
| [Native knowledge authoring](knowledge-authoring.md) | Templates, previews, validation, independent requirements, review and evidence | Generate a procedure and specification from an empty directory |
| [`workflow` extension programming](workflow-extension-programming.md) | Python, Perl, shell, arguments, help, completion | Implement a parameterized operation |
| [`workflow` execution and composition](workflow-execution-and-composition.md) | Roles, scheduling, exports, reusable packages, outcome-dependent execution | Inspect and execute a role-based procedure |
| [Portable spring–mass replay](spring-mass-export.md) | Single-role export, native/replay comparison, independent evidence | Review a portable scientific calculation |
| [`vigilia` specification development](vigilia-specification-development.md) | Exact, regex, interactive and artifact checks, tags, reports, manual generation | Define, publish and verify product behavior |
| [Executable technical documentation](../document-workflows.md) | Named and tagged procedures in Markdown | Select, extract and execute documentation |
| [AI-assisted engineering](ai-assisted-engineering.md) | Drafting, knowledge queries and review | Verify a proposed change without an AI account |
| [Integrated engineering example](integrated-engineering-example.md) | Build, verify, diagnose and seal | Exercise a complete C project lifecycle |
| [CPU scheduling verification](cpu-scheduling-verification.md) | Gap-log normalization, quantization, tolerance, timelines | Synthetic scheduling observations |
| [Signal-processing verification](signal-processing-verification.md) | Shared graph, FFT, statistics, residuals, interactive dossier and optional parameter sweep | Eight sampled signal values |
| [Statistical verification](statistical-verification.md) | Filtering, binning, statistical policies, interactive tables | Synthetic service latency distribution |

For generator-based alternatives to hand-written plugins and YAML, start with
the [knowledge authoring guide](../user-guide/knowledge-authoring.md). It covers
offline previews, templates, validation and optional AI-assisted proposals.

## Run the examples

Install both tools using the [installation guide](../installation.md). From a repository checkout, the document processor runs the marked local exercises with a temporary working directory and HOME, which it removes afterwards. For example:

```bash
python3 configured-workflows/document-workflows.py list docs/tutorials/workflow-extension-programming.md
python3 configured-workflows/document-workflows.py validate docs/tutorials/workflow-extension-programming.md
python3 configured-workflows/document-workflows.py execute docs/tutorials/workflow-extension-programming.md --tags tutorial --trusted
```

Replace the filename to try another page. Alternatively use the installed automation configuration's `documentation workflow_execute` operation (see the [document workflow guide](../document-workflows.md)). Every page is independent; run all marked blocks on that page in order because later blocks use state created earlier. The exercises use Bash, Python 3, Perl and the installed engines. The integrated example also needs a C compiler and the installed report tools. No privileged operations, Docker daemon, SSH server or AI token are needed for the marked exercises. Optional exploratory commands are deliberately unmarked. The three processing tutorials use the source checkout tools and checked-in example data. They explicitly derive and check independent references, verify pass/fault/recovery in separate reports, validate and seal those reports, and publish/package the retained failure without modifying it. They require no real-time kernel, audio device, browser, encoder or external numerical library.

For manual experimentation, run a separate Bash session with a disposable HOME and working directory rather than installing the tutorial project into your regular account. To retain generated artifacts, select a fresh existing `--cwd` for the processor; HOME remains temporary and any launcher links are removed with it. Review the code first: `--trusted` authorizes normal shell execution, not sandboxed execution. Do not copy unreviewed AI-generated commands into it.

## Launch the processing tutorials with automation-workflow

From the source checkout, use the installed `automation-workflow` configuration
(or install/update it following the [installation guide](../installation.md)).
These three operations have topic-specific help and completion:

```bash
automation-workflow documentation tutorial_cpu_scheduling --help
automation-workflow documentation tutorial_signal_processing --help
automation-workflow documentation tutorial_statistical_verification --help
```

Review the linked tutorial page before authorizing its execution. For example,
run the complete signal exercise, retaining the reports and publication under
HOME and opening the dossier when all checks pass:

```bash
automation-workflow documentation tutorial_signal_processing -- --trusted --show
```

The named workflows execute the **same marked documentation** as the CI
regressions. They do not duplicate the derivation or verification commands.
The verification stage intentionally introduces a product defect and expects
`vigilia` to report a failed assertion, with no execution errors. The tutorial
fails if this expectation, recovery, or evidence validation is not satisfied.

| Option | Effect |
| --- | --- |
| `--trusted` | Required to execute the reviewed document; normal shell execution, not a sandbox. |
| `--through inspect` | Inspect only; no application or converter invocation. |
| `--through reference` | Inspect, derive and independently check the references. |
| `--through verification` | Also run the pass / intentional failure / recovery sequence. |
| `--through publication` | Complete the exercise, validate and package the publication (default). |
| `--workspace DIRECTORY` | Retain results in a new directory (existing parent) or an existing empty directory. Default: create a fresh directory under HOME. |
| `--show` | Open the resulting publication with `xdg-open` after a successful complete exercise; optional, not part of CI. |

For example, to examine the reference before running verification:

```bash
automation-workflow documentation tutorial_cpu_scheduling -- \
    --trusted --through reference
```

Every invocation executes a prefix of the marked blocks in one shell, beginning
with inspection. It does **not** resume a previous workspace. To proceed to the
next stage, use a fresh workspace and select a later `--through` value. The
launcher prints the next command and retains the current files for inspection.
For a complete exercise it prints the publication archive location and a quoted
`xdg-open` command. Failed executions also retain the workspace for diagnosis.
`--show` can itself fail if a browser is unavailable; this does not change the
already recorded verification or publication results.

Use the existing `workflow` dry-run option to inspect the scheduled launcher
without creating a workspace or running the tutorial:

```bash
automation-workflow documentation tutorial_signal_processing --dry-run -- \
    --trusted --through verification
```

Application and comparison parameters remain those declared in the tutorial;
these options control the tutorial's orchestration, not the product behavior.
Interactive numerical and multimedia controls are browser-local presentation
controls. Delete the retained workspace when no longer needed, or retain it
under your evidence policy.

## Go deeper

The [builtin manual source](../../workflow-engine-manual-builtin.rst), the [feature-testing configuration](../../vigilia/specifications/workflow-configurations/feature-testing/README.md), the [`vigilia` specification library](../../vigilia/specifications/) and the [reference index](../../README.md#documentation-and-examples) provide the next level of detail. The [CI architecture](../ci-cd-architecture.md) explains how process knowledge, product knowledge and independent evidence validation fit together.

The [technical tutorial module](../../vigilia/specifications/20_vigilia/18_technical_tutorials.module.yml) executes each marked page independently in the smoke and regression profiles. Run `python3 ci/tests/test-technical-tutorials.py --validate-only` from the repository root for syntax and inventory checks without the installed engines.

After completing the signal tutorial's optional D10a/D10b exercises,
[run a bounded parameter sweep](signal-processing-verification.md#optional-parameter-sweep-d10c)
using independently prepared references. This separate optional exercise retains
one native verification report per configuration; the four-stage tutorial
launcher remains unchanged.

For a self-contained introduction to the parameter sweep exploration, use
the [demo target](../demos/README.md): `automation-workflow demo signal_sweep
-- --trusted --show`. It performs the reference setup and both sweeps
without requiring any preceding optional tutorial steps. The demo target
also provides launchers for the existing three processing tutorials and
the integrated engineering example.

# Technical tutorials

These pages are for engineers who have completed the [first examples](../../README.md#getting-started-with-workflow) and want to discover what they can program with the tools. Each page opens with a short teaser (a few minutes), then walks through an extension or specification. Follow the reference links when you need more depth.

| Tutorial | Technical surface | Local exercise |
| --- | --- | --- |
| [Workflow extension programming](workflow-extension-programming.md) | Python, Perl, shell, arguments, help, completion | Implement a parameterized operation |
| [Workflow execution and composition](workflow-execution-and-composition.md) | Roles, scheduling, exports, reusable packages, outcome-dependent execution | Inspect and execute a role-based procedure |
| [Vigilia specification development](vigilia-specification-development.md) | Exact, regex, interactive and artifact checks, tags, reports, manual generation | Define, publish and verify product behavior |
| [Executable technical documentation](../document-workflows.md) | Named and tagged procedures in Markdown | Select, extract and execute documentation |
| [AI-assisted engineering](ai-assisted-engineering.md) | Drafting, knowledge queries and review | Verify a proposed change without an AI account |
| [Integrated engineering example](integrated-engineering-example.md) | Build, verify, diagnose and seal | Exercise a complete C project lifecycle |
| [CPU scheduling verification](cpu-scheduling-verification.md) | Gap-log normalization, quantization, tolerance, timelines | Synthetic scheduling observations |
| [Signal-processing verification](signal-processing-verification.md) | Shared graph, FFT, statistics, residuals, interactive dossier | Eight sampled signal values |
| [Statistical verification](statistical-verification.md) | Filtering, binning, statistical policies, interactive tables | Synthetic service latency distribution |

## Run the examples

Install both tools using the [installation guide](../installation.md). From a repository checkout, the document processor runs the marked local exercises with a temporary working directory and HOME, which it removes afterwards. For example:

```bash
python3 configured-workflows/document-workflows.py list docs/tutorials/workflow-extension-programming.md
python3 configured-workflows/document-workflows.py validate docs/tutorials/workflow-extension-programming.md
python3 configured-workflows/document-workflows.py execute docs/tutorials/workflow-extension-programming.md --tags tutorial --trusted
```

Replace the filename to try another page. Alternatively use the installed automation configuration's `documentation workflow_execute` operation (see the [document workflow guide](../document-workflows.md)). Every page is independent; run all marked blocks on that page in order because later blocks use state created earlier. The exercises use Bash, Python 3, Perl and the installed engines. The integrated example also needs a C compiler and the installed report tools. No privileged operations, Docker daemon, SSH server or AI token are needed for the marked exercises. Optional exploratory commands are deliberately unmarked. The three processing tutorials use the source checkout tools and checked-in example data. They explicitly derive and check independent references, verify pass/fault/recovery in separate reports, validate and seal those reports, and publish/package the retained failure without modifying it. They require no real-time kernel, audio device, browser, encoder or external numerical library.

For manual experimentation, run a separate Bash session with a disposable HOME and working directory rather than installing the tutorial project into your regular account. To retain generated artifacts, select a fresh existing `--cwd` for the processor; HOME remains temporary and any launcher links are removed with it. Review the code first: `--trusted` authorizes normal shell execution, not sandboxed execution. Do not copy unreviewed AI-generated commands into it.

## Go deeper

The [builtin manual source](../../workflow-engine-manual-builtin.rst), the [feature-testing configuration](../../vigilia/specifications/workflow-configurations/feature-testing/README.md), the [Vigilia specification library](../../vigilia/specifications/) and the [reference index](../../README.md#documentation-and-examples) provide the next level of detail. The [CI architecture](../ci-cd-architecture.md) explains how process knowledge, product knowledge and independent evidence validation fit together.

The [technical tutorial module](../../vigilia/specifications/20_vigilia/18_technical_tutorials.module.yml) executes each marked page independently in the smoke and regression profiles. Run `python3 ci/tests/test-technical-tutorials.py --validate-only` from the repository root for syntax and inventory checks without the installed engines.

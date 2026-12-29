# Documentation audit of `workflow` and `vigilia`

**Audited revision:** `6474dc173d0168c09567d17435fd83934dfcd550` (master, merged 26 December 2026).
**Recorded:** 27 December 2026.

This report records the findings at the audited revision, not the state after
the associated documentation consolidation. It preserves the findings and
recommendations of the original audit, with minor clarifications.

## 1. Executive summary

The project now has substantial technical documentation, executable tutorials
and reproducible demonstrations. Its documentation is better suited to engineers
who already understand the project than to new users simply wanting to start.

| Area | Assessment |
| --- | --- |
| Introduction | Very good |
| Installation | Good, with a notable omission |
| Getting-started examples | Very good |
| Separate beginner manuals | Incomplete |
| `workflow` extension programming | Good |
| `workflow` configuration reference | Needs improvement |
| `vigilia` specification language reference | Needs improvement |
| Advanced verification and processing | Excellent technical coverage |
| Interactive publications and experimentation | Excellent technical coverage |
| Demonstrations | Very good |
| CI/CD and assurance | Very good |
| Navigation | Good, needs restructuring |
| README currency | Mostly current; understates recent development |
| Published builtin PDF | Outdated |
| Executable documentation validation | A particular strength |

Consolidate documentation before introducing major new functionality.

## 2. Bundle and test results

The supplied Git bundle was independently verified, cloned and checked with
`git fsck --full`. It contained complete history, master at `6474dc1`,
2,057 commits, 585 tracked files and a clean checkout. The merged tree was
identical to tested development commit `341aa29`.

The supplied acceptance logs showed 49 processing tests and 21 configured
workflow tests passing, plus the Chromium authorization/epoch test, installed
configuration integration, native retained collection demo, demo manual and
smoke profile (exit 0). Deliberate mismatch outcomes were expected by the outer
tests. D12b.3 was accepted, completing the planned D0–D12 cycle.

## 3. Current documentation structure

At the audited revision the repository had 50 tracked Markdown documents and
about 87,400 words in the principal corpus, plus RST/PDF, help pages and test
specifications. README links to applications, installation, basic and combined
exercises, technical programming and domain tutorials, demos, references and CI.
Documents have grown incrementally and sometimes mix tutorials, implementation
contracts, historical design and future roadmap.

## 4. Best entry point

The root README is the best first entry. Its three opening paragraphs clearly
distinguish executable process knowledge (`workflow`) from executable product
knowledge (`vigilia`). The greeting example is deliberately small.

| Objective | Starting point |
| --- | --- |
| Understand the project | README; applications |
| Install | Installation guide; README |
| Basic `workflow` | README `workflow` example; execution tutorial |
| Basic `vigilia` | README `vigilia` example; specification tutorial |
| Programming | `workflow` extension and execution tutorials |
| Product manuals | Specification manuals |
| Integration | Integrated engineering tutorial |
| Advanced verification | CONVERSIONS; processing architecture |
| Interactive exploration | Demo catalog; retained collection |
| CI and assurance | CI guide; architecture and evidence |

There was no central docs/README.md. Create one with audience- and task-oriented
reading paths, leaving the public README approachable.

## 5. Basic documentation

Introductory tutorials exist, but separate, complete beginner manuals do not.
The `workflow` example teaches project_start, configuration_install, discovery,
execution, dry-run, interactions and a simple shell operation with help. A
non-programmer should also learn how to run existing projects, create targets
and shell workflows, pass arguments, share a configuration, generate a manual
and troubleshoot without needing Perl or Python.

`vigilia`'s README and specification tutorial already teach minimal configuration,
YAML tests, exact and regex output, exit status, interaction, file assertions,
selection, reports and documentation. Native maintenance commands are poorly
discoverable in Markdown: configuration-create, module-create, command-add,
command-correct, command-update, module-update, module-renumber, report-summaries.
An independent beginner guide should teach project creation, assertions,
inspection, selection, outcomes, diagnostics, controlled maintenance of expected
behavior and product manuals. Captured product output is a proposal, not automatic
proof of what is correct. Keep processing graphs and assurance out of this guide.

## 6. Sophisticated documentation

`workflow` tutorials and specialist guides cover Python/Perl/shell extensions,
argument handling, help and completion, reusable packages, roles, scheduling,
dry-run, outcome-dependent execution and executable documentation. A consolidated
configuration/programming reference should explain project layout, targets/roles,
`workflow` registry, naming, configuration responsibilities, scheduling options,
quoting, failure propagation, roles and packages.

The `vigilia` module format guide (22 lines) describes file organization, not the
entire specification language. Consolidate configuration, module/command/test
fields, documentation, harness/preparation/cleanup, interaction, output matching,
numerical comparison, selection, requirements, processing, typed parameters and
outcome semantics, connected to working fixtures.

Advanced coverage is extensive: CONVERSIONS (664 lines), processing architecture
(1,697), publication (1,613), utilities (257), signal tutorial (584), retained
collection demo (447), sweep demo (257). Sequential derivation, checkpoints,
graphs, numerical utilities, provenance, reference lifecycle, portable
multimedia/interactive publications, typed application/processing/presentation
parameters, indexed benchmarks, overrides, sweeps, comparison of independent
experiments, collections, SQLite, on-demand detail, browser exploration,
approved proposals/execution and new epochs are all documented. There is no
major missing recent capability; finding the relevant part is the difficulty.

CI/evidence coverage includes native and JUnit results, run metadata, report
analysis, integrity, traceability, assurance policies, independent approval,
structured execution diagnostics, stage plans and hosted artifact retrieval.
Preserve the distinction between engineering assurance and qualification or
certification claims.

## 7. README connectivity

The local inline Markdown link audit inspected 335 links in 50 Markdown files,
with no missing paths or unresolved ordinary heading anchors. Forty-eight
Markdown documents were reachable from README. Two were not:
docs/vigilia-exit-code-exact-output-design.md and
docs/workflow-python-inline-cache.md. External website availability was not
checked. The substantial issue is choosing the next document, not broken paths.
Add navigation by tasks: verify, generate manual, analyze numerical data,
publish, explore parameters, execute reviewed experiments, CI and assurance.

## 8. README currency

The opening, elementary examples and technical links are broadly current.
Describing declarative processing as merely evolving understates completed
capabilities. Explicitly introduce interactive engineering documentation and
reproducible computational experimentation.

Installation does not prominently explain installing the repository's
automation-workflow configuration. A new user may build both engines yet not
be able to launch demos. The recipe exists in the document-workflow guide:
enter configured-workflows, run configuration_install with --commands
--no-bash-completion, put user bin directories on PATH, return to checkout.

The demo index still calls browser execution future work. Distinguish portable
read-only HTML from explicitly provisioned trusted local reviewed execution
(not hosted or sandboxed), and describe automatic epoch creation in the demo.
The processing architecture is based on historical audit 132f7b1 and still
notes D12b.3 awaiting acceptance. Preserve history but state current availability.

## 9. Builtin `workflow` manual

The linked PDF was generated 17 June 2026 and last committed 20 June. Its RST
source was partially updated 20 December without regenerating the PDF. The
audit found 36 explicit builtin-named help handlers across the engine, 26 RST
operation entries and 25 PDF entries. Missing names were ai_document_query,
ai_set_api_token, colour_configuration_validate, configuration_browse,
git_move_files_across_keep_history, git_remove_all_history, package_dependencies,
packages, qemu_qcow2_mount and workflow_import.

Clarification: five of those handlers belong to distinct builtin package
namespaces (Git, Buildroot and Qemu), not the core builtin target. Buildroot
package methods include incomplete implementations. Document namespace and
status explicitly rather than treating all as available core operations.

Both committed artifacts use old ai_query PDF + query syntax. Actual command
help separates ai_query QUERY (generate project manual) and ai_document_query
PDF QUERY. The PDF also describes legacy installation and colour options.
AI examples querying the stale PDF may produce stale advice. Regenerate from
current help and add synchronization checks. The dynamically generated demo
manual is separate and not affected by this specific defect.

## 10. Executable documentation

The README's five marked workflows, eight technical tutorial documents and
four marked workflows in each of the two demo documents passed independent
Bash syntax/inventory validation. Native smoke and regression execute the real
README and technical tutorials through modules 16_readme_tutorials.module.yml
and 18_technical_tutorials.module.yml. Extend this approach to beginner guides.

Suggested maintenance commands: automation-workflow documentation validate,
check_links and check_manuals. The source distribution's EXTRA_DIST list omits
a number of docs, including installation and builtin manuals. Verify the
distribution rather than assuming matching Git contents; no tarball was built
during the original audit.

## 11. Recommended architecture

Keep README for introduction, then central docs/README.md, installation,
user-guide (`workflow`, `vigilia`, integrated use), tutorials, demos, reference,
engineering and design. Do not gratuitously move legacy linked files. Instead
add navigation and consolidate gradually.

| Type | Question |
| --- | --- |
| User manual | How do I use the software? |
| Tutorial | How do I learn to implement something? |
| Demonstration | What can the software achieve? |
| Technical reference | What precisely is supported? |
| Architecture/design | Why and how should it evolve? |

## 12. Proposed documentation roadmap

| Milestone | Work | Priority |
| --- | --- | --- |
| DOC1 | README, installation, demo index | High |
| DOC2 | Builtin manual regeneration and validation | High |
| DOC3 | Basic `workflow` manual | High |
| DOC4 | Basic `vigilia` manual | High |
| DOC5 | Central index and audience paths | High |
| DOC6 | `workflow` configuration/programming reference | Medium |
| DOC7 | `vigilia` configuration/specification reference | Medium |
| DOC8 | Advanced processing/publication/experiment navigation | Medium |
| DOC9 | Automated links, inventory, manuals checks | Medium |
| DOC10 | Distribution completeness and release-oriented user testing | Medium |

DOC1–DOC5 are the highest immediate value for new users and introductions
at universities, engineering organizations and conferences.

## 13. Overall conclusion

The bundle is valid, the merged source matches tested development, and advanced
documentation is extensive. The question is whether each audience receives the
right level of information. Introductory examples and demos are already strong;
beginner manuals, formal reference organization and updating public-facing
documents plus the builtin PDF are the priorities. Make the basic functionality
as accessible as the sophisticated functionality. This is a natural consolidation
phase after D0–D12.

Scope: this original audit only inspected the bundle, acceptance logs and
documentation, ran syntax validation and Git/link checks, and did not change
source. It is not a full native execution rerun or release qualification.

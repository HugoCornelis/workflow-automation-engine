# Applications and design principles

[Back to the README](../README.md)

`workflow` and `vigilia` separate two complementary forms of engineering
knowledge. A project workflow captures the procedure and its execution
context; a product specification captures expected behavior and provides a
basis for verification and user-facing documentation. Both can be shared as
Git repositories, reviewed and evolved with the system, either alongside the
product source or in independent knowledge repositories. Neither requires AI at
execution time, although AI can help draft, query and explain the knowledge.

For the responsibilities of the engines, configurations, specifications and
CI infrastructure, see [component responsibilities](ci-cd-architecture.md#component-responsibilities).

## `workflow` configurations

- **Project wrappers:** Centralize project-specific command lines for building,
  debugging, testing and operating a system. Discover targets, operations and
  configuration through Bash completion and generated help and manuals.
- **Portable process knowledge:** Generate a reviewed, standalone Bash artifact
  from a supported resolved workflow with [`--export-sh`](user-guide/workflow.md#export-a-procedure-as-bash).
  Use it for independent reproduction, handover, CI integration or execution on
  a target without the workflow engine. Keep the original workflow configuration
  authoritative and verify replay behavior with `vigilia`.
- **Library and executable wrappers:** Integrate existing tools rather than
  replacing them. For example, wrap Linux kernel compilation and QEMU debugging,
  or Yocto/Buildroot builds, defconfig and recipe discovery, and emulation.
- **Infrastructure maintenance:** Use roles for local and remote accounts,
  SSH, Docker containers and `tmux` sessions. Coordinate inspection of processes,
  ports, supervisors, services and container state with tools such as `ps`,
  `lsof`, `ss`, `systemctl` and `docker ps` to understand system behavior.
- **System integration and device fleet simulation:** Coordinate repositories,
  version compatibility, build variants, firmware and supporting components
  such as QEMU, Grafana and hawkBit. Capture how the pieces are assembled and
  operated, including provisioning and failure scenarios.
- **CI/CD orchestration:** Reuse build, verification and diagnostic operations
  across repositories, environments and target platforms. Keep engineering
  procedures separate from a particular CI provider's job configuration.

Configurations can use shell operations and Perl or Python plugins. See the
[extension-plugin license permission](../license-exceptions.txt) for the
conditions under which plugins can be distributed under other licenses.
Project-local [colour rules](workflow-native-colour.md) can highlight domain
specific information without requiring `grc`.

## `vigilia` specification libraries

`vigilia` was originally used for documentation and testing of the GENESIS
neural simulation system. Its test specifications can model real use cases
and supply source material for user manuals and tutorials as well as unit,
regression, integration and interactive command-line verification.

Modules may be grouped hierarchically and selected by tags, so different
audiences can receive different views of one specification library rather than
maintaining duplicate documentation trees. A specification library can be
inspected without executing commands, converted to HTML, LaTeX or PDF
documentation, and executed to generate native and JUnit results.
Docker harnesses can provide isolated test environments when needed.

For assurance use cases, the repository supports structured outcomes,
requirements traceability, provenance and evidence integrity; these mechanisms
support engineering review but do not by themselves establish qualification,
certification or product compliance. See the [CI architecture](ci-cd-architecture.md)
and [assurance policy](vigilia-assurance-policy.md) for details.


## Numerical verification and interactive engineering documentation

Use [processing pipelines](reference/vigilia-processing.md) for normalized
signals, CPU timelines, statistical distributions and other derived domains.
Expected artifacts and observed artifacts are compared by declared contracts;
figures and residuals make the original outcomes understandable but do not
replace the verification verdict.

[Publications and experiments](reference/vigilia-publication.md) combine
portable specifications, retained evidence, parameter sweeps, exact typed
queries and independently recorded experiments. A browser may filter, compare
and display retained values without rerunning the application. An optional
trusted local explorer supports explicit review and execution of approved
points, retaining new evidence instead of editing existing results. The
[demonstrations](demos/README.md) teach the distinction.

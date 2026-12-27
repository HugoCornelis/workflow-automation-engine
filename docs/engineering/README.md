# Engineering, CI and assurance documentation

[Documentation index](../README.md) · [Reference](../reference/README.md)

For a development checkout, start with the [CI guide](../../ci/README.md).
Use the smoke profile during routine development and the broader profiles in
appropriate provisioned environments when accepting a release. A valid
report or integrity envelope may record a failed gate.

| Task | Resource |
| --- | --- |
| Understand component responsibilities | [CI architecture](../ci-cd-architecture.md) |
| Choose CI stages and interpret skips/blocked work | [Profile inventory](../ci-test-profile-inventory.md), [execution metadata](../../ci/EXECUTION.md) |
| Retrieve hosted job results | [Artifact downloads and diagnostics](../../ci/ARTIFACTS.md) |
| Validate reports and native/JUnit results | [Report tools](../vigilia-report-tools.md), [JUnit](../vigilia-junit.md), [counters](../vigilia-report-counters.md), [run metadata](../vigilia-run-metadata.md) |
| Preserve independently checkable evidence | [Evidence integrity](../vigilia-evidence-integrity.md), [CI evidence](../../ci/CI-EVIDENCE.md) |
| Trace requirements and review policy claims | [Requirements trace](../vigilia-requirements-trace.md), [assurance policy](../vigilia-assurance-policy.md) |
| Configure Docker harnesses | [Docker preparation](../vigilia-docker-preparation.md), [CI pilot](../ci-docker-pilot.md) |
| Maintain executable document examples | [Document workflows](../document-workflows.md), [contributing](../../CONTRIBUTING.md) |

These mechanisms support engineering assurance and reproducibility. They
are not claims of tool qualification, certification or suitability for
a specific safety-critical system. Keep independently retained pins and
signing approvals separate from the evidence they authenticate.

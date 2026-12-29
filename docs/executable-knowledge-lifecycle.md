# Executable knowledge lifecycle

[Documentation](README.md) · [Applications](applications.md)

Engineering knowledge answers two different questions: **how should an
operation be performed?** (process knowledge, `workflow`), and **what must be
true of the product?** (product knowledge, `vigilia`). Keep the acceptance
criteria independent of the implementation, so a change to the procedure
cannot silently redefine correctness. Both kinds of knowledge are native
source, stored in Git and reviewable without executing the procedure.

## From requirements to retained evidence

```text
Human expertise and independent requirements
                 |
          Author or propose (human / AI)
                 |
       +---------+----------+
       |                    |
  Process knowledge    Product knowledge
  workflow sources     vigilia specifications
       |                    |
       +---------+----------+
                 |
       Preview, validate, review
                 |
            Version control
                 |
       Execute and verify product
                 |
       Retain and validate evidence
                 |
       Independent review / policy
                 |
       Publish selected knowledge and evidence
                 |
       Refine requirements and repeat
```

| Stage | Process knowledge | Product knowledge |
| --- | --- | --- |
| Define | Inputs, procedure, roles and intended artifact | Independently justified expectation, tolerance and requirement identity |
| Author | Import explicit commands or write Python, Perl or shell | Create modules and declarations, or implement an independent comparator |
| Review | Inspect source, scheduling and execution context | Check coverage, independence and suitability of assertions |
| Execute | Perform the approved procedure | Exercise the product and record assertion outcomes |
| Retain | Record source and execution context | Preserve expected/observed data, reports and provenance |
| Publish | Generate a procedure manual | Generate a specification manual or publish retained verification results |

A script can encode a procedure; `workflow` adds a project vocabulary of targets,
operations and roles, scheduling, discovery, composition and help. It does not
make arbitrary shell code safe or automatically portable. `vigilia` turns product
requirements into independently executable checks; recording output from a
successful run is only an observation, not an independent requirement. A
changed observation is a reason to investigate, not to accept a new expectation.

## Review is a separate activity

Preview and syntax/structural validation are useful before committing changes,
but neither is a security or scientific review. Review source, requirements,
role mappings, selected files and the proposed diff. Keep credentials and
machine-specific data outside shared knowledge; execution still depends on
compatible tools, data and configured environments.

AI is optional. It can draft procedures, suggest assertions and explain
observations. Reviewers establish requirements and decide whether the proposal
is suitable. Native verification executes independently of the model, and a
passing test cannot justify an untested requirement. See
[AI-assisted engineering](tutorials/ai-assisted-engineering.md).

## Distinct evidence claims

| Mechanism | What it establishes | What it does not establish |
| --- | --- | --- |
| Native assertions | Outcomes for the actual selected tests | Exhaustive product correctness |
| [Requirements traceability](vigilia-requirements-trace.md) | Explicit mappings and recorded coverage | Adequacy of the requirements themselves |
| [Run metadata](vigilia-run-metadata.md) | Consistent retained execution identity and status | Authenticity of all external inputs |
| [Evidence seal and signature](vigilia-evidence-integrity.md) | File integrity and, with trusted keys, signer identity | Independent technical approval or a passing run |
| [Assurance policy](vigilia-assurance-policy.md) | Satisfaction of configured policy and independently signed approval where required | Regulatory certification or qualification of the tools |

A reviewer can inspect source and independent criteria, validate retained
reports and signatures, and use the explicit approval workflow. Do not equate
publication, a signed manifest or AI commentary with approval. Preserve failed
runs as evidence when useful; recovery is a new execution, not a rewrite of
past results.

[Specification manuals](vigilia-specification-manuals.md) document selected
expected behavior without executing it. [Retained publications](reference/vigilia-publication.md)
show validated observations, comparisons and figures; viewing does not execute
an application. For an end-to-end introduction see
[native knowledge authoring tutorial](tutorials/knowledge-authoring.md), then the
[integrated engineering tutorial](tutorials/integrated-engineering-example.md).

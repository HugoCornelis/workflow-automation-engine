# Documentation consolidation roadmap

[Design index](README.md) · [Original audit](documentation-audit-6474dc1.md)

The D0–D12 processing cycle was merged in master `6474dc1`. Its acceptance
does not transfer automatically to a subsequent documentation revision. This
consolidation addresses the audit findings without changing the product
verification or execution contracts.

| Milestone | Work in this series | Acceptance |
| --- | --- | --- |
| DOC1 | README, installation, demo catalog and D12 description | Review the introductory pages and launch a demo |
| DOC2 | Source-derived RST and PDF builtin reference including package help | Verify source and PDF pin/inventory; compare installed help |
| DOC3 | Independent beginner `workflow` manual | Execute the real marked guide |
| DOC4 | Independent beginner `vigilia` manual | Execute pass, intentional mismatch, manual and recovery |
| DOC5 | Audience-oriented documentation map and README reachability | Offline link and anchor checks |
| DOC6 | Configuration and programming field guides | Review against current native help and plugin examples |
| DOC7 | `vigilia` configuration and specification field guides | Review against native help and tested fixtures |
| DOC8 | Advanced processing, publication and experiment maps | Follow links; run retained-collection demo |
| DOC9 | Documentation adapters, Bash checks, links and manual check | Unit tests, installed `workflow` discovery and smoke profile |
| DOC10 | Explicit distribution entries and release checklist | Build/extract actual tarball; test a clean installation |

All ten milestones have implementation changes in the series. Full native
acceptance, archive extraction testing, and independent beginner usability
review remain release activities. The offline source-derived reference does
not replace live generated project manuals.

Future work is driven by observed gaps rather than feature count:

- Observe a new reader independently installing and running the basic guides.
- Maintain reference coverage as interfaces change; add an executable example
  for important additions and keep current help, completion and manuals aligned.
- Test the actual source archive, not just its distribution manifest.
- Continue scaling and functionality development only against explicit
  requirements, preserving independent evidence and authorization boundaries.

See the [release checklist](documentation-release-checklist.md) for the
commands and criteria.

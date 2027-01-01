# Portable scientific process knowledge: spring–mass replay

[Technical tutorials](README.md) · [Shell export contract](../design/workflow-shell-export.md)

For an ideal undamped spring–mass oscillator, the equation of motion is
`m x'' + k x = 0`. With mass 2 kg, stiffness 8 N/m, initial displacement
0.25 m and initial velocity zero, the angular frequency is 2 rad/s and the
energy is 0.25 J. The analytic trajectory is sampled at intervals of π/8 s.
This example verifies a calculation, not measurements of a physical spring.

The [model](../../examples/spring-mass-export/model.py) implements the
calculation. A separate [verification program](../../examples/spring-mass-export/verify.py)
and [Vigilia specification](../../examples/spring-mass-export/vigilia/specifications/trajectory.module.yml)
state independent phase landmarks and energy invariants. They also compare
native and replay artifacts. A paper could cite and distribute these sources,
the generated shell procedure, and the retained evidence together. The
verification covers the stated finite samples, not every possible trajectory.

## Generate and replay

Run this marked exercise with the [tutorial runner](README.md#run-the-examples).
The workflow embeds the reviewed Python model as literal shell source so the
export requires Bash and Python 3 but no plugin file or workflow engine at the
destination. The original source remains authoritative.

<!-- workflow: id=scientific-replay tags=tutorial,local,ci:smoke,ci:regression -->
```bash
repository=$(cd "$(dirname "$WV_DOCUMENT")/../.." && pwd -P)
workflow builtin project_start wv-spring
workflow builtin configuration_install -- --commands --no-bash-completion --engine-path "$(command -v workflow)"
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
wv-spring-workflow builtin target_add science 'Spring-mass calculation' -- --install-commands-python
cp -r "$repository/examples/spring-mass-export/". .
cat > wv-spring-commands-science.py <<'PY'
from pathlib import Path
import shlex


def science_trajectory(argv):
    source = Path('model.py').read_text(encoding='utf-8')
    execute_command_array(['python3 -c ' + shlex.quote(source) + ' > trajectory.csv'],
                          {'role': global_roles['laptop']})


def science_trajectory_help(command, argv):
    return 'Compute an ideal harmonic oscillator trajectory.'


def science_trajectory_completor(command, argv, analysis):
    return {}


def science_target_fixture(argv):
    # A fictional target role; export selects it without attempting SSH.
    role = {'name': 'demo-target', 'remote_policy': 'ssh never-contact.invalid'}
    execute_command_array(['mkdir -p etc', "printf '%s\\n' 'device_mode=simulation' > etc/device.ini"],
                          {'role': role})


def science_target_fixture_help(command, argv):
    return 'Install a harmless target configuration fixture.'


def science_target_fixture_completor(command, argv, analysis):
    return {}

PY

python3 "$repository/ci/workflow-export-artifacts.py" per-role \
    --output-directory exports --role localuser@localhost -- \
    wv-spring-workflow science trajectory
script=exports/role-001.sh
python3 "$repository/ci/workflow-export-artifacts.py" inspect "$script"
script_sha=$(sha256sum "$script" | cut -d' ' -f1)
wv-spring-workflow science trajectory
mkdir replay
(cd replay && ../"$script" --dry-run && test ! -e trajectory.csv && ../"$script")
cmp trajectory.csv replay/trajectory.csv
vigilia --console-type linear --output-xml-junit --reporting-directory report-pass
python3 "$repository/ci/workflow-export-artifacts.py" attach report-pass "$script" --expected-sha256 "$script_sha"
python3 "$repository/ci/workflow-export-artifacts.py" verify-binding report-pass --expected-sha256 "$script_sha"
python3 "$repository/bin/vigilia-evidence" seal report-pass
python3 "$repository/bin/vigilia-evidence" verify report-pass
```
<!-- workflow: end -->

The demo records the digest locally; independent reviewers should record a
trusted digest separately and verify the source revision, full script, product
contract and evidence. The seal is unsigned. Policy evaluation, signing and
independent approval remain separate activities; see the
[assurance orchestration guide](../design/workflow-shell-export.md#artifact-identity-and-independent-assurance).

## Embedded-system handover

The same single-role projection is useful when a development workstation has
`workflow` installed but a target does not. This second local exercise uses
an explicitly named fictional SSH role, exports only that role, and transfers
the procedure to a disposable directory that stands in for a target filesystem.
The script does not retain the SSH transport. No actual board is contacted or
modified.

<!-- workflow: id=target-handover tags=tutorial,local,ci:smoke,ci:regression -->
```bash
python3 "$repository/ci/workflow-export-artifacts.py" per-role \
    --output-directory target-export --role demo-target -- \
    wv-spring-workflow science target_fixture
mkdir simulated-target
cp target-export/role-001.sh simulated-target/install-fixture.sh
(
    cd simulated-target
    bash ./install-fixture.sh --dry-run
    test ! -e etc/device.ini
    bash ./install-fixture.sh
    test "$(cat etc/device.ini)" = 'device_mode=simulation'
)
```
<!-- workflow: end -->

For a real board, review the manifest and transfer the script and any required
companion files over the approved deployment channel. Inspect and dry-run on
the target before execution. An image without Bash or a required application
cannot replay this example. Use independent Vigilia assertions for hardware
identity, software revision, configuration, expected artifacts and failure
boundaries. This local tutorial does not assert hardware equivalence.

"""Independent product contract: phase landmarks, energy and replay equivalence."""
import csv
import math
from pathlib import Path
import sys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(path):
    with path.open(newline='') as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == ['time_s', 'position_m', 'velocity_m_per_s', 'energy_j'], 'unexpected columns')
        rows = list(reader)
    require(len(rows) == 9, 'expected nine samples')
    # Independent reference phase landmarks, not a second invocation of model.py.
    diagonal = math.sqrt(2) / 8
    positions = [0.25, diagonal, 0, -diagonal, -0.25, -diagonal, 0, diagonal, 0.25]
    velocities = [0, -2*diagonal, -0.5, -2*diagonal, 0, 2*diagonal, 0.5, 2*diagonal, 0]
    for index, row in enumerate(rows):
        t, x, v, energy = (float(row[key]) for key in reader.fieldnames)
        require(all(math.isfinite(value) for value in (t, x, v, energy)), 'non-finite sample')
        require(math.isclose(t, index * math.pi / 8, abs_tol=1e-10), 'wrong sample time')
        require(math.isclose(energy, 0.25, abs_tol=1e-10), 'energy not conserved')
        require(math.isclose(v*v + 4*x*x, 0.25, abs_tol=1e-10), 'state violates energy invariant')
        require(math.isclose(x, positions[index], abs_tol=1e-10), 'wrong position at phase landmark')
        require(math.isclose(v, velocities[index], abs_tol=1e-10), 'wrong velocity at phase landmark')
    return path.read_bytes()


def main():
    try:
        require(len(sys.argv) == 3, 'usage: verify.py NATIVE.csv REPLAY.csv')
        native, replay = (check(Path(name)) for name in sys.argv[1:])
        require(native == replay, 'native and exported trajectory bytes differ')
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f'spring-mass verification: {error}', file=sys.stderr)
        return 1
    print('Spring-mass phase landmarks, energy and native/replay equivalence verified')
    return 0


if __name__ == '__main__':
    sys.exit(main())

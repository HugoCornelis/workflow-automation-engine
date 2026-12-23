#!/usr/bin/env python3
"""Small, dependency-free applications for the declarative graph example."""

from pathlib import Path
import sys


def values(filename):
    return [int(line) for line in Path(filename).read_text().splitlines()]


def write(filename, data):
    Path(filename).write_text(''.join(f'{value}\n' for value in data))


def main(argv):
    operation, *args = argv
    if operation == 'produce':
        # A deterministic application generating two separate artifacts.
        write('observed.txt', [1, 2, 3, 4])
        write('observed-offset.txt', [10])
    elif operation == 'split':
        samples, even, odd = args
        data = values(samples)
        write(even, data[::2]); write(odd, data[1::2])
    elif operation == 'combine':
        even, odd, offset, output = args
        data = values(even) + values(odd)
        write(output, [sum(data) + sum(values(offset))])
    elif operation == 'residual':
        expected, actual, output = args
        e, a = values(expected), values(actual)
        if len(e) != len(a):
            raise ValueError('incompatible sample lengths')
        residual = [right - left for left, right in zip(e, a)]
        write(output, residual)
        return int(any(residual))
    elif operation == 'summarize':
        residual, output = args
        write(output, [sum(abs(value) for value in values(residual))])
    else:
        raise ValueError(f'unknown operation: {operation}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, IndexError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)

#!/usr/bin/env python3
"""Deterministic stand-in for an application generating eight signal samples."""
import argparse
import csv
import os
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--amplitude', type=float, default=1.0)
args = parser.parse_args()
samples = [args.amplitude * value for value in (0, 1, 0, -1, 0, 1, 0, -1)]
# An injected application defect, not an altered reference or tolerance.
if os.environ.get('WV_SIGNAL_FAULT') == '1':
    samples[1] = 0.25 * args.amplitude
with Path('observed.csv').open('w', newline='', encoding='utf-8') as stream:
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['build', 'sample'])
    writer.writerows(('observed', value) for value in samples)

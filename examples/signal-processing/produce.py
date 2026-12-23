#!/usr/bin/env python3
"""Deterministic stand-in for an application generating eight signal samples."""
import csv
import os
from pathlib import Path

samples = [0, 1, 0, -1, 0, 1, 0, -1]
# An injected application defect, not an altered reference or tolerance.
if os.environ.get('WV_SIGNAL_FAULT') == '1':
    samples[1] = 0.25
with Path('observed.csv').open('w', newline='', encoding='utf-8') as stream:
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['build', 'sample'])
    writer.writerows(('observed', value) for value in samples)

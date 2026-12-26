#!/usr/bin/env python3
"""Synthetic service measurements with a deliberately controllable defect."""
import csv
import os
from pathlib import Path

values = [1, 2, 2, 3]
if os.environ.get('WV_STATISTICS_FAULT') == '1':
    values[2] = 4
with Path('observed.csv').open('w', newline='', encoding='utf-8') as stream:
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['build', 'latency_ms'])
    writer.writerows(('observed', value) for value in values)

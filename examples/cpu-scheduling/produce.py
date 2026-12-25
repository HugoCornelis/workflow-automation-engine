#!/usr/bin/env python3
"""Synthetic scheduler gap log; not a measurement of the host kernel."""
import os
from pathlib import Path

first = 16.120 if os.environ.get('WV_CPU_FAULT') == '1' else 15.140
Path('observed.log').write_text(
    'Test options: CPU=1 priority=80 runtime=5 ms deadline=5 ms period=20 ms duration=1000 ms wait=no\n'
    'Observed >1 ms execution gaps: 2\n'
    f'  gap[00] =   {first:.3f} ms\n'
    '  gap[01] =   15.130 ms  (sample timeline 35.199 ms)\n',
    encoding='utf-8')

#!/usr/bin/env python3
"""Independent numerical, statistical and rendering checks; no native engine required."""

import cmath
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
UTILITY = ROOT / 'bin/vigilia-process'
CPU = ROOT / 'bin/cpu_timeline_compare'


class UtilityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='vigilia-utility-')
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.input = self.directory / 'input with spaces.csv'
        self.output = self.directory / 'output.csv'
        self.input.write_text('value\n1\n2\n3\n4\n')

    def invoke(self, command, *args, status=0, program=UTILITY):
        p = subprocess.run([str(program), command, *map(str, args)],
                           cwd=self.directory, capture_output=True, text=True, timeout=10)
        self.assertEqual(p.returncode, status, p.stdout + p.stderr)
        return p

    def transform(self, command, *args, status=0):
        return self.invoke(command, '--input', self.input, '--output', self.output, *args, status=status)

    def rows(self):
        with self.output.open(newline='') as source:
            reader = csv.reader(source)
            return next(reader), [[float(v) for v in row] for row in reader]

    def comparison(self, actual, *args, status=0):
        path = self.directory / 'actual.csv'
        path.write_text(actual)
        return self.invoke('compare', '--expected', self.input, '--actual', path,
                           '--output', self.output, *args, status=status)

    def test_select_textual_columns_and_order(self):
        self.input.write_text('volatile,value,label\n"build,123",1,"A,B"\n')
        self.transform('select', '--columns', 'label', 'value')
        self.assertEqual(self.output.read_text(), 'label,value\n"A,B",1\n')

    def test_quantization_ties_even_and_scale(self):
        self.input.write_text('value\n0.25\n0.75\n-0.25\n-0.75\n')
        self.transform('normalize', '--quantum', '0.5')
        self.assertEqual(self.rows()[1], [[0], [1], [0], [-1]])
        self.transform('normalize', '--scale', '2', '--offset', '1')
        self.assertEqual(self.rows()[1], [[1.5], [2.5], [0.5], [-0.5]])

    def test_statistics_population_variance(self):
        self.transform('statistics', '--column', 'value')
        self.assertEqual(self.rows(), (['count', 'mean', 'population_variance', 'minimum', 'maximum'], [[4, 2.5, 1.25, 1, 4]]))

    def test_histogram_endpoints_and_internal_boundary(self):
        self.input.write_text('value\n0\n0.25\n0.5\n0.75\n1\n')
        self.transform('histogram', '--column', 'value', '--lower', '0', '--upper', '1', '--bins', '2')
        self.assertEqual(self.rows(), (['lower', 'upper', 'count'], [[0, .5, 2], [.5, 1, 3]]))

    def test_histogram_refuses_outliers(self):
        self.transform('histogram', '--column', 'value', '--lower', '0', '--upper', '3', '--bins', '3', status=2)
        self.assertFalse(self.output.exists())

    def test_fft_known_sine_dc_nyquist_and_impulse(self):
        for values, expected in [([0, 1, 0, -1] * 2, [0, 0, 1, 0, 0]),
                                 ([3] * 8, [3, 0, 0, 0, 0]),
                                 ([1, -1] * 4, [0, 0, 0, 0, 1]),
                                 ([1] + [0] * 7, [.125, .25, .25, .25, .125])]:
            with self.subTest(values=values):
                self.input.write_text('value\n' + '\n'.join(map(str, values)) + '\n')
                self.transform('spectrum', '--column', 'value', '--sample-rate', '8')
                header, rows = self.rows()
                self.assertEqual(header, ['frequency_hz', 'amplitude'])
                self.assertEqual([r[0] for r in rows], list(range(5)))
                for row, amplitude in zip(rows, expected):
                    self.assertAlmostEqual(row[1], amplitude, places=12)

    def test_fft_against_independent_direct_dft(self):
        samples = [0.2, -1.5, 2.3, 0.7, -2.0, 0.0, 1.1, -0.5,
                   3.2, 0.4, -0.8, 1.9, -0.2, 0.6, -1.4, 2.1]
        n = len(samples)
        self.input.write_text('value\n' + '\n'.join(map(str, samples)) + '\n')
        self.transform('spectrum', '--column', 'value', '--sample-rate', '32')
        for k, (frequency, amplitude) in enumerate(self.rows()[1]):
            expected = abs(sum(x * cmath.exp(-2j * math.pi * k * i / n)
                               for i, x in enumerate(samples))) / n
            expected *= 1 if k in (0, n // 2) else 2
            self.assertEqual(frequency, 2 * k)
            self.assertAlmostEqual(amplitude, expected, places=12)

    def test_fft_rejects_non_power_of_two_and_invalid_rate(self):
        self.input.write_text('value\n1\n2\n3\n')
        self.transform('spectrum', '--column', 'value', '--sample-rate', '8', status=2)
        self.input.write_text('value\n1\n2\n')
        self.transform('spectrum', '--column', 'value', '--sample-rate', '0', status=2)
        self.assertFalse(self.output.exists())

    def test_absolute_relative_and_exact_comparison(self):
        self.input.write_text('value\n0\n100\n')
        self.comparison('value\n0.125\n101\n', '--absolute', '.125', '--relative', '.01')
        self.assertEqual(json.loads(self.output.read_text())['verdict'], 'passed')
        mismatch = self.comparison('value\n0.125\n101\n', status=1)
        self.assertIn('MISMATCH: 2 value(s) outside tolerance', mismatch.stdout)
        record = json.loads(self.output.read_text())
        self.assertEqual(record['mismatch_count'], 2)
        self.assertEqual(record['residual'], [[.125], [1]])
        # Symmetric relative tolerance, no implicit leading-row alignment.
        self.input.write_text('value\n101\n')
        self.comparison('value\n100\n', '--relative', '.01')

    def test_structure_mismatch_not_error_or_silent_alignment(self):
        for actual in ('value\n2\n3\n4\n', 'different\n1\n2\n3\n4\n'):
            mismatch = self.comparison(actual, status=1)
            self.assertIn('MISMATCH: table shape differs', mismatch.stdout)
            record = json.loads(self.output.read_text())
            self.assertFalse(record['shape_matches'])
            self.assertIsNone(record['residual'])
            self.assertEqual(record['verdict'], 'failed')

    def test_residual_extraction_and_svg(self):
        self.comparison('value\n1\n3\n3\n4\n', status=1)
        report = self.directory / 'comparison.json'
        self.output.rename(report)
        self.invoke('residual', '--input', report, '--output', self.output)
        self.assertEqual(self.rows()[1], [[0], [1], [0], [0]])
        figure = self.directory / 'figure.svg'
        self.invoke('plot', '--input', self.output, '--output', figure, '--column', 'value')
        xml = ET.parse(figure).getroot()
        self.assertEqual(xml.tag, '{http://www.w3.org/2000/svg}svg')
        self.assertEqual(len(xml.find('{http://www.w3.org/2000/svg}polyline').get('points').split()), 4)

    def test_malformed_csv_and_nonfinite_never_match(self):
        for bad in ('value\nNaN\n', 'value\ninf\n', 'value\nabc\n', 'value\n1,2\n', 'value,value\n1,2\n', 'value\n', 'value\n"1\n'):
            with self.subTest(bad=bad):
                self.comparison(bad, status=2)
                self.assertFalse(self.output.exists())

    def test_invalid_tolerance_and_overflow_are_errors(self):
        for flag, value in (('--absolute', '-1'), ('--absolute', 'nan'), ('--relative', '1'), ('--relative', 'inf')):
            self.comparison(self.input.read_text(), flag, value, status=2)
            self.assertFalse(self.output.exists())
        self.input.write_text('value\n1e308\n')
        self.comparison('value\n-1e308\n', status=2)
        self.transform('normalize', '--scale', '10', status=2)
        self.assertFalse(self.output.exists())

    def test_refuse_input_alias_and_preserve_existing_output_on_error(self):
        original = self.input.read_bytes()
        for target in (self.input, self.directory / 'alias'):
            if target != self.input:
                os.link(self.input, target)
            self.invoke('normalize', '--input', self.input, '--output', target, status=2)
        self.assertEqual(self.input.read_bytes(), original)
        self.output.write_text('previous output')
        self.transform('normalize', '--quantum', '-1', status=2)
        self.assertEqual(self.output.read_text(), 'previous output')
        self.assertFalse(list(self.directory.glob('.vigilia-process-*')))

    def test_plot_escapes_labels_and_constant_single_sample(self):
        self.input.write_text('a<&\n3\n')
        self.transform('plot', '--column', 'a<&')
        root = ET.parse(self.output).getroot()
        self.assertEqual(root.find('{http://www.w3.org/2000/svg}title').text, 'a<&')
        self.assertIsNotNone(root.find('{http://www.w3.org/2000/svg}circle'))

    def test_bad_cpu_timeline_and_tolerances_are_errors(self):
        header = '# columns: process run_ms\n'
        self.input.write_text(header + 'P0 1\n')
        actual = self.directory / 'actual.timeline'
        for body in (header + 'P0 nan\n', header + 'P0 inf\n', header + 'P0 abc\n',
                     '# columns: process run_ms run_ms\nP0 1 1\n', header + header + 'P0 1\n'):
            actual.write_text(body)
            self.invoke('--expected', self.input, '--actual', actual, status=2, program=CPU)
        actual.write_text(header + 'P0 1\n')
        for args in (('--default-ms', 'nan'), ('--default-ms', '-1'), ('--quantum-ms', 'inf'), ('--column-ms', 'unknown=1')):
            self.invoke('--expected', self.input, '--actual', actual, *args, status=2, program=CPU)

    def test_cpu_structural_mismatch_still_is_failure(self):
        self.input.write_text('# columns: process run_ms\nP0 1\n')
        actual = self.directory / 'actual.timeline'
        actual.write_text('# columns: process run_ms\nP1 1\n')
        self.invoke('--expected', self.input, '--actual', actual, status=1, program=CPU)

    def test_legacy_numerical_comparator_characterization(self):
        # Characterize, rather than silently change, the legacy fallback.
        source = (ROOT / 'perl/Neurospaces/Tester.pm').read_text()
        start = source.index('\nsub numerical\n')
        function = source[start:source.index('\n}\n', start) + 3]
        code = function + r'''
my $test = {description => 'legacy audit'};
for my $case (["x 100", "x 100.05"], ["x 100", "x 101"],
              [join("\n", (("extra 99") x 6), "x 100"), "x 100"]) {
    my $r = numerical($test, @$case, 'different');
    print "VERDICT:", ($r eq '' ? 'match' : 'mismatch'), "\n";
}
'''
        p = subprocess.run(['perl', '-e', code], text=True, capture_output=True, timeout=10)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([line for line in p.stdout.splitlines() if line.startswith('VERDICT:')],
                         ['VERDICT:match', 'VERDICT:mismatch', 'VERDICT:match'])


if __name__ == '__main__':
    unittest.main(verbosity=2)

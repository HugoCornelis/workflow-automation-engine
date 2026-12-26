#!/usr/bin/env python3
"""Exercise production publication functions without loading the full engine."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / 'bin/vigilia').read_text()


def function(name, start=0):
    """Extract a top-level Perl function (closing brace at column zero)."""
    begin = SOURCE.index(f'\nsub {name}\n', start)
    end = SOURCE.index('\n}\n', begin) + 3
    return SOURCE[begin:end]


def perl(driver, data=None):
    result = subprocess.run(['perl', '-e', driver], cwd=ROOT,
                            input=json.dumps(data), text=True, capture_output=True,
                            timeout=15, check=False)
    if result.returncode:
        raise AssertionError(result.stderr + result.stdout)
    return result.stdout


class InspectionBoundaryTests(unittest.TestCase):
    def test_classifier_does_not_run_external_tester(self):
        start = SOURCE.index('package Heterarch::Test::CommandTest;')
        driver = r'''
use strict;
use warnings;
use JSON::PP;
package Heterarch::Test::CommandTest;
my $option_timeout_multiplier = 1;
''' + function('rebless', start) + r'''
package main;
my $test = JSON::PP::decode_json(do { local $/; <STDIN> });
my $classified = Heterarch::Test::CommandTest::rebless($test);
print ref($classified);
'''
        with tempfile.TemporaryDirectory() as work:
            marker = Path(work) / 'executed'
            data = {'tester': {'shell': f'touch {marker}; printf ok', 'expected': 'ok'}}
            self.assertEqual(perl(driver, data),
                             'Heterarch::Test::CommandTest::Interactive::ShellTester')
            self.assertFalse(marker.exists())

    def test_conversion_only_for_started_runtime_assertions(self):
        driver = r'''
use strict;
use warnings;
use JSON::PP;
use Time::HiRes ();
my $global_result_recorder;
my $global_test_report = {};
my $global_previous_command_side_effects;
my $option_verbose = 0;
package Heterarch::Test::CommandTest;
''' + function('ct_run_complete') + r'''
sub check_exit_code { $_[2] }
package Context;
sub get_module_definition { {} }
sub get_command_definition { {} }
sub ec_examine { $_[3]->{not_started} ? 'excluded' : '' }
sub ec_end { }
package Reporter;
sub report_progress { }
sub report_test_completed { }
package Executor;
sub ex_ct_run { {} }
sub ex_supports_runtime_assertions { $_[0]->{runtime} }
package main;
my @converted;
sub ct_conversion_verify { push @converted, $_[0]->{name}; return {} }
my $data = JSON::PP::decode_json(do { local $/; <STDIN> });
for my $runtime (0,1) {
    for my $test (@{$data->{command_tests}}) {
        $test->{conversion} = {};
        bless($test, 'Heterarch::Test::CommandTest')->ct_run_complete(
            bless({reporter => bless({}, 'Reporter')}, 'Context'),
            bless({runtime=>$runtime}, 'Executor'));
    }
}
print JSON::PP::encode_json(\@converted);
'''
        self.assertEqual(json.loads(perl(driver, {'command_tests': [
            {'name': 'selected'}, {'name': 'excluded', 'not_started': 1}]})), ['selected'])


# Use the actual shared semantic model and the two production renderers,
# including the existing escaping and Verbatim helpers.
FORMATTER = 'package Heterarch::Test::Output::Formatter;'
HTML = 'package Heterarch::Test::Output::Formatter::HTMLTable;'
LATEX = 'package Heterarch::Test::Output::Formatter::Latex;'


def functions(package, names):
    start = SOURCE.index(package)
    return '\n'.join(function(name, start) for name in names)


def render(test, limit=0, concise='extended', single=False):
    driver = r"""
use strict;
use warnings;
use JSON::PP;
my $option_output_concise;
my $option_output_content_line_limit;
""" + FORMATTER + '\n' + functions(FORMATTER, (
        '_documentation_value', '_read_documentation_variants',
        '_command_test_documentation_blocks', '_documentation_block_content',
    )) + '\n' + HTML + '\nour $output_file;\n' + functions(HTML, (
        '_output_html_escape', '_output_html_limited_content',
        '_output_html_environment_prompt', '_output_html_command_test_description',
        '_output_html_command_test_specification',
    )) + '\n' + LATEX + '\nour $output_file;\n' + functions(LATEX, (
        '_output_latex', '_output_latex_environment_prompt',
        '_output_latex_command_test_description', '_output_latex_command_test_specification',
    )) + r"""
package main;
my $data = JSON::PP::decode_json(do { local $/; <STDIN> });
my $test = bless $data->{test}, 'SelectedAssertion';
$option_output_concise = $data->{concise};
$option_output_content_line_limit = $data->{limit};
my $ss = {ct_1=>$data->{single}, cd_1=>$data->{single}};
my @blocks = Heterarch::Test::Output::Formatter::_command_test_documentation_blocks($test, $option_output_concise);
my ($html, $latex) = ('', '');
open($Heterarch::Test::Output::Formatter::HTMLTable::output_file, '>', \$html) or die $!;
Heterarch::Test::Output::Formatter::HTMLTable::_output_html_command_test_description($test,$ss);
Heterarch::Test::Output::Formatter::HTMLTable::_output_html_command_test_specification($test,$ss);
close($Heterarch::Test::Output::Formatter::HTMLTable::output_file) or die $!;
open($Heterarch::Test::Output::Formatter::Latex::output_file, '>', \$latex) or die $!;
Heterarch::Test::Output::Formatter::Latex::_output_latex_command_test_description($test,$ss);
Heterarch::Test::Output::Formatter::Latex::_output_latex_command_test_specification($test,$ss);
close($Heterarch::Test::Output::Formatter::Latex::output_file) or die $!;
print JSON::PP::encode_json({blocks=>\@blocks, html=>$html, latex=>$latex});
"""
    return json.loads(perl(driver, {'test': test, 'limit': limit,
                                   'concise': concise, 'single': int(single)}))


class SemanticRenderingTests(unittest.TestCase):
    def assert_block(self, result, label, content):
        from html import escape
        self.assertIn([label, content], [block[:2] for block in result['blocks']])
        # Labels contain no markup; HTML body is escaped; LaTeX body is literal.
        self.assertIn(label, result['html'])
        self.assertIn(label, result['latex'])
        self.assertIn(escape(content).replace('&#x27;', '&#39;'), result['html'])
        self.assertIn(content, result['latex'])

    def test_literal_zero_input_status_and_declared_timing(self):
        result = render({'write': '0', 'read': '0', 'exit_code': 0, 'wait': 0, 'timeout': 5})
        for label, content in [('The input to the application is:', '0'),
                               ('Expected application output: (literal match)', '0'),
                               ('Required exit status:', '0'),
                               ('Wait before checking output (seconds):', '0'),
                               ('Declared timeout (seconds):', '5')]:
            self.assert_block(result, label, content)
        self.assertIn('<pre>0</pre>', result['html'])
        self.assertIn('\n0\n\\end{Verbatim}', result['latex'])

    def test_exact_empty_and_exit_only_distinct_from_absent(self):
        result = render({'read': {'exact': ''}, 'exit_code': 7}, concise='manual')
        self.assert_block(result, 'Expected complete remaining output (exact):', '(empty string)')
        self.assert_block(result, 'Required exit status:', '7')
        exit_only = render({'exit_code': 0})
        self.assertEqual([block[:2] for block in exit_only['blocks']], [['Required exit status:', '0']])
        self.assertNotIn('Declared timeout', exit_only['html'])
        self.assertEqual(render({})['blocks'], [])

    def test_regular_expression_and_complete_expect_vector(self):
        result = render({'read': ['-re', r'^error [0-9]+ <&>$']})
        self.assert_block(result, 'Expected output pattern (regular expression):', r'^error [0-9]+ <&>$')
        vector = ['-re', 'one', '-ex', 'two']
        result = render({'read': vector})
        self.assertEqual(result['blocks'][0][0], 'Expected output (Expect arguments):')
        self.assertEqual(json.loads(result['blocks'][0][1]), vector)
        self.assertNotIn('ARRAY(0x', result['html'] + result['latex'])

    def test_alternatives_preserve_known_help_variants(self):
        result = render({'read': {'alternatives': ['format_a & text', 'format_b & text']}})
        self.assert_block(result, 'Expected application output: (alternative 1 of 2)', 'format_a & text')
        self.assert_block(result, 'Expected application output: (alternative 2 of 2)', 'format_b & text')

    def test_file_references_without_reading_or_substituting_contents(self):
        result = render({'read': {'application_output_file': 'a <&>.txt',
                                  'expected_output_file': 'missing-reference.txt',
                                  'expected_output': 'unused-inline'}})
        self.assert_block(result, 'Application output file:', 'a <&>.txt')
        self.assert_block(result, 'Reference output file:', 'missing-reference.txt')
        self.assertNotIn('unused-inline', result['html'] + result['latex'])
        result = render({'read': {'application_output_file': 'a.txt', 'expected_output': '0'}})
        self.assert_block(result, 'Expected artifact contents:', '0')

    def test_shell_and_conversion_are_described_not_executed(self):
        with tempfile.TemporaryDirectory() as work:
            marker = Path(work) / 'executed'
            shell = f'touch {marker}; printf probe'
            result = render({'read': {'shell': shell}, 'shell': shell,
                             'conversion': {'actual': {'base': 'missing'}, 'type': 'unavailable'}})
            self.assert_block(result, 'Command generating expected output (not executed for publication):', shell)
            self.assert_block(result, 'Pre-comparison shell command:', shell)
            self.assertIn('Declared conversion clause', result['html'])
            self.assertIn('unavailable', result['latex'])
            result = render({'tester': {'shell': shell, 'expected': '^probe$'}})
            self.assert_block(result, 'External tester command:', shell)
            self.assert_block(result, 'External tester expected pattern:', '^probe$')
            self.assertFalse(marker.exists())

    def test_metadata_not_truncated_and_both_formats_share_body_limit(self):
        data = {'read': {'exact': 'first\nsecond\nthird'}, 'requirements': ['REQ-1', 'REQ-2'],
                'context_path': '1/_1/_1', 'white_space': 'ignore',
                'numerical_compare': 0, 'string_only': 1}
        result = render(data, limit=1)
        self.assert_block(result, 'Requirement identifiers:', 'REQ-1\nREQ-2')
        self.assert_block(result, 'Specification context path:', '1/_1/_1')
        self.assert_block(result, 'Numerical comparison setting (assertion):', '0')
        self.assert_block(result, 'String-only comparison setting (assertion):', '1')
        self.assert_block(result, 'Whitespace comparison setting:', 'ignore')
        for output in (result['html'], result['latex']):
            self.assertIn('first', output)
            self.assertIn('cut at 1 lines', output)
            self.assertNotIn('second', output)
            self.assertNotIn('third', output)
        self.assert_block(render(data), 'Expected complete remaining output (exact):', 'first\nsecond\nthird')

    def test_object_calls_and_unusual_mapping_are_not_pointer_strings(self):
        calls = [{'method': 'set', 'arguments': [0, 'foo']}]
        result = render({'write': calls, 'read': '0'})
        self.assertEqual(json.loads(result['blocks'][0][1]), calls)
        self.assert_block(result, 'Expected object result:', '0')
        result = render({'read': {'unknown': 'value'}})
        self.assertEqual(json.loads(result['blocks'][0][1]), {'unknown': 'value'})
        self.assertIn('consult specification', result['html'])
        self.assertNotIn('HASH(0x', result['html'] + result['latex'])

    def test_control_characters_and_verbatim_delimiter(self):
        result = render({'read': {'exact': 'a\x00\r\n\\end{Verbatim}\nb'}})
        self.assertIn(r'a\x00\x0D', result['html'])
        self.assertIn(r'a\x00\x0D', result['latex'])
        self.assertIn(r'\x5Cend{Verbatim}', result['latex'])
        self.assertEqual(result['latex'].count('\\end{Verbatim}'), 1)
        self.assertNotIn('\x00', result['html'] + result['latex'])

    def test_single_assertion_description_is_not_hidden(self):
        result = render({'description': 'verify the status', 'exit_code': 0}, single=True)
        self.assertIn('Verify the status', result['html'])
        self.assertIn('Verify the status', result['latex'])


if __name__ == '__main__':
    unittest.main(verbosity=2)

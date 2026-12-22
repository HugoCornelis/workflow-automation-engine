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
package Heterarch::Test::CommandDefinition;
my $option_tags = [];
my $option_tag_query;
my $global_previous_command_side_effects;
my $global_test_report = {};
''' + function('cd_run') + r'''
package Heterarch::Test::CommandTest;
sub rebless { }
sub ct_run_complete { return $_[0]->{not_started} ? 'not started' : '' }
package Context;
sub get_module_definition { {} }
sub ec_examine { '' }
sub ec_end { }
package Executor;
sub ex_cd_start { }
sub ex_supports_runtime_assertions { $_[0]->{runtime} }
package main;
my @converted;
sub ct_conversion_verify { push @converted, $_[0]->{name} }
my $data = JSON::PP::decode_json(do { local $/; <STDIN> });
for my $runtime (0,1) {
    Heterarch::Test::CommandDefinition::cd_run($data, bless({}, 'Context'), bless({runtime=>$runtime}, 'Executor'));
}
print JSON::PP::encode_json(\@converted);
'''
        self.assertEqual(json.loads(perl(driver, {'command_tests': [
            {'name': 'selected'}, {'name': 'excluded', 'not_started': 1}]})), ['selected'])


if __name__ == '__main__':
    unittest.main(verbosity=2)

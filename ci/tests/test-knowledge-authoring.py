#!/usr/bin/env python3
"""Exercise production authoring helpers without executing project procedures."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


def perl(code, value):
    return subprocess.run(['perl', '-MJSON::PP', '-e', code], input=json.dumps(value),
                          text=True, capture_output=True, check=True, cwd=ROOT).stdout


class GeneratorTests(unittest.TestCase):
    def test_command_round_trip(self):
        source = (ROOT / 'bin/workflow').read_text()
        renderer = source[source.index('sub _workflow_commands_2_implementation\n'):
                          source.index('# given a workflow name in one word')]
        commands = ['printf "hello"', "printf '%s' '\\path'", 'echo $HOME', 'echo a\nb']
        for count in (0, 1, 2, 3, 4):
            for language in ('python', 'perl'):
                with self.subTest(count=count, language=language):
                    generated = perl('our $global_field_project_configuration; ' + renderer +
                                     'my $a=decode_json(do { local $/; <STDIN> }); '
                                     'print _workflow_commands_2_implementation($a->[0],"none",$a->[1],"demo","run");',
                                     [language, commands[:count]])
                    if language == 'python':
                        seen = []
                        env = dict(execute_command=seen.append, execute_command_array=seen.extend)
                        exec(compile(generated, '<generated>', 'exec'), env)
                        env['demo_run']([])
                    else:
                        seen = json.loads(perl(generated + '\npackage Command; '
                            'our @seen; sub execute_shell_command {push @seen, $_[0]} '
                            'sub execute_shell_command_array {push @seen, @{$_[0]}} '
                            'demo_run([]); print JSON::PP::encode_json(\\@seen);', None))
                    self.assertEqual(seen, commands[:count])

    def test_shell_script_presentation_and_argument_round_trip(self):
        source = (ROOT / 'bin/workflow').read_text()
        scheduler = source[source.index('sub schedule_operation_execute\n'):
                           source.index('sub schedule_operation_execute_call\n')]
        code = ('use lib "perl"; our $global_field_project_configuration; '
                'my $a=decode_json(do {local $/; <STDIN>}); '
                '$global_field_project_configuration={sources_configuration_data_directory=>$a->[0]}; '
                + scheduler + '\npackage Command; sub execute_shell_command { print $_[0] } '
                'package main; schedule_operation_execute({operation_implementation=>"Command::examples_sh_run",'
                'operation_type=>"sh",command_line_arguments=>$a->[1],target=>"examples_sh"});')
        self.assertEqual(perl(code, ['/home/user/project', []]),
                         '/home/user/project/examples_sh/run.sh')
        self.assertEqual(perl(code, ['/home/user/project', ['plain']]),
                         "/home/user/project/examples_sh/run.sh 'plain'")
        arguments = ['', 'with spaces', "apostrophe's", '$HOME', '; echo injected',
                     'a\nb', 'back\\slash', '*']
        with tempfile.TemporaryDirectory() as directory:
            for name in ('safe', "space and apostrophe's; dollar$"):
                with self.subTest(name=name):
                    root = Path(directory) / name
                    script = root / 'examples_sh/run.sh'
                    script.parent.mkdir(parents=True)
                    script.write_text('#!/bin/sh\nprintf "%s\\0" "$@"\n')
                    script.chmod(0o755)
                    scheduled = perl(code, [str(root), arguments])
                    seen = subprocess.check_output(['bash', '-c', scheduled])
                    self.assertEqual(seen, b'\0'.join(x.encode() for x in arguments) + b'\0')

    def test_parameterized_template(self):
        code = ('use lib "perl"; use Neurospaces::KnowledgeAuthoring; '
                'my $a=decode_json(do {local $/; <STDIN>}); '
                'print Neurospaces::KnowledgeAuthoring::parameterized_python(@$a);')
        generated = perl(code, ['demo_run', ['printf "%s" "$value"'], ['value:string:default'], 'Demo', None])
        seen = []
        env = dict(execute_command_array=seen.extend)
        exec(compile(generated, '<generated>', 'exec'), env)
        env['demo_run'](['--value', 'a; echo injected'])
        actual = subprocess.check_output(['bash', '-c', seen[0]], text=True)
        self.assertEqual(actual, 'a; echo injected')

    def test_module_layout_options(self):
        code = ('use lib "perl"; use Neurospaces::Tester::Authoring; '
                'my $a=decode_json(do {local $/; <STDIN>}); '
                'print encode_json(Neurospaces::Tester::Authoring::module_layout(@$a));')
        for options, expected in [([None, None], 1), ([True, None], 1),
                                  ([False, None], 0), ([None, True], 0),
                                  ([None, False], 1)]:
            with self.subTest(options=options):
                self.assertEqual(json.loads(perl(code, options)), expected)
        for options in ([True, True], [False, False], [True, False]):
            with self.subTest(options=options), self.assertRaises(subprocess.CalledProcessError):
                perl(code, options)

    def test_interactive_template(self):
        code = ('use lib "perl"; use Neurospaces::Tester::Authoring; '
                'my $a=decode_json(do {local $/; <STDIN>}); '
                'print encode_json(Neurospaces::Tester::Authoring::build_command(@$a));')
        result = json.loads(perl(code, ['dialog', 'Check reply', dict(template='interactive', prompt='Ready?', send='yes', exact='OK', exit_code=0)]))
        self.assertEqual(result['command_tests'][0]['read'], 'Ready?')
        self.assertEqual(result['command_tests'][1]['write'], 'yes')
        self.assertEqual(result['command_tests'][1]['read'], {'exact': 'OK'})


class AIProposalTests(unittest.TestCase):
    def test_mock_response_validation(self):
        code = (r'use lib "perl"; use Neurospaces::KnowledgeAuthoring; '
                r'package Fake; sub response_create {my ($s,%o)=@_; die "not authoring" unless $o{authoring}; '
                r'return {status=>"completed",output_text=>JSON::PP::encode_json($s->{proposal})};} '
                r'sub response_extract_text {$_[1]{output_text}} package main; '
                r'my $a=decode_json(do {local $/; <STDIN>}); '
                r'my $p=Neurospaces::KnowledgeAuthoring::ai_proposal($a->[0],"request",[],{},bless({proposal=>$a->[1]},"Fake")); '
                r'print encode_json($p);')
        good = dict(description='Check', commands=['echo hello'], unresolved=[])
        self.assertEqual(json.loads(perl(code, ['workflow', good])), good)
        unresolved = dict(unresolved=['Missing acceptance threshold'])
        self.assertEqual(json.loads(perl(code, ['specification', unresolved])), unresolved)
        for bad in [dict(good, commands=[]), dict(good, unexpected='bad'), dict(good, unresolved=None)]:
            with self.assertRaises(subprocess.CalledProcessError):
                perl(code, ['workflow', bad])

    def test_shared_client_payload(self):
        code = (r'use lib "perl"; use AI::OpenAI; package FakeUA; '
                r'sub request {my ($s,$r)=@_; my $p=JSON::PP::decode_json($r->content); '
                r'die "incorrect payload" unless !$p->{stream} && !$p->{store} && $p->{text}{format}{type} eq "json_object"; '
                r'require HTTP::Response; my $r=HTTP::Response->new(200); $r->content(q({"status":"completed"})); return $r;} '
                r'package main; my $c=AI::OpenAI->new(api_key=>"mock",ua=>bless({},"FakeUA")); '
                r'print encode_json($c->response_create(input=>"request",authoring=>1,instructions=>"JSON"));')
        self.assertEqual(json.loads(perl(code, None)), {'status': 'completed'})


class PlanTests(unittest.TestCase):
    def run_plan(self, plan):
        return subprocess.run(['perl', '-Iperl', '-MNeurospaces::KnowledgeAuthoring', '-MJSON::PP',
            '-e', 'my $p=decode_json(do {local $/; <STDIN>}); Neurospaces::KnowledgeAuthoring::apply_plan($p);'],
            input=json.dumps(plan), text=True, capture_output=True, cwd=ROOT)

    def test_preflight_and_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / 'old'; new = Path(tmp) / 'new'
            old.write_text('old')
            plan = [dict(path=str(new), after='created'), dict(path=str(old), before='stale', after='changed')]
            self.assertNotEqual(self.run_plan(plan).returncode, 0)
            self.assertFalse(new.exists())
            plan[1]['before'] = 'old'
            self.assertEqual(self.run_plan(plan).returncode, 0)
            self.assertEqual(old.read_text(), 'changed')
            self.assertEqual(new.read_text(), 'created')
            self.assertNotEqual(self.run_plan(plan).returncode, 0)

    def test_symlink_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'target'; target.write_text('original')
            link = Path(tmp) / 'link'; link.symlink_to(target)
            self.assertNotEqual(self.run_plan([dict(path=str(link), before='original', after='new')]).returncode, 0)
            self.assertEqual(target.read_text(), 'original')


class ValidationTests(unittest.TestCase):
    def test_syntax_is_nonexecuting(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / 'marker'
            code = ('use Neurospaces::KnowledgeAuthoring; my $a=decode_json(do {local $/; <STDIN>}); '
                    'print encode_json(Neurospaces::KnowledgeAuthoring::syntax_check(@$a));')
            env = dict(__import__('os').environ, PERL5LIB=str(ROOT / 'perl'))
            for kind, text, expected in [('python', f'open({str(marker)!r}, "w")', None),
                                        ('shell', f'touch {marker}', None),
                                        ('perl', f'BEGIN {{open my $f, ">", "{marker}"}}', 'warning'),
                                        ('python', 'def broken(', 'error'), ('shell', 'if true; then', 'error')]:
                result = subprocess.run(['perl', '-MJSON::PP', '-e', code], input=json.dumps([kind, text]),
                                        text=True, capture_output=True, check=True, env=env)
                data = json.loads(result.stdout)
                self.assertEqual(data['severity'] if data else None, expected)
                self.assertFalse(marker.exists())

    def test_declarative_structure_and_errors(self):
        code = ('use lib "perl"; use Neurospaces::Tester::Authoring; '
                'my $a=decode_json(do {local $/; <STDIN>}); my @issues; '
                r'Neurospaces::Tester::Authoring::validate_command($a, "spec", \@issues, 1); print encode_json(\@issues);')
        valid = dict(command='false', description='Failure expected', command_tests=[dict(description='check', read={'exact': '---'}, exit_code=1, requirements=['REQ-1'])])
        self.assertEqual(json.loads(perl(code, valid)), [])
        valid['command_tests'][0].update(exit_code=256, expected_exit_code=1, requirements=['1-REQ', 'REQ-1', 'REQ-1'])
        issues = json.loads(perl(code, valid))
        self.assertEqual({i['path'].rsplit('/', 1)[-1] for i in issues}, {'exit_code', 'expected_exit_code', 'requirements'})


YAML_AVAILABLE = subprocess.run(['perl', '-MYAML::PP', '-e', '1'], capture_output=True).returncode == 0


@unittest.skipUnless(YAML_AVAILABLE, 'native YAML::PP dependency not installed')
class SpecificationTests(unittest.TestCase):
    def call(self, code, payload):
        return subprocess.run(['perl', '-Iperl', '-MNeurospaces::Tester::Authoring', '-MJSON::PP', '-e',
            'my $a=decode_json(do {local $/; <STDIN>}); ' + code], input=json.dumps(payload),
            text=True, capture_output=True, check=True, cwd=ROOT).stdout

    def test_module_plan_defaults_to_file_structured(self):
        import yaml
        for options in ({}, {'structured': None}, {'structured': True}, {'structured': False}):
            with self.subTest(options=options), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                code = ('my $p=Neurospaces::Tester::Authoring::module_plan($a->[0], "demo", "Demo", $a->[1]); '
                        'print Neurospaces::KnowledgeAuthoring::plan_json($p);')
                plan = json.loads(self.call(code, [tmp, options]))['changes']
                structured = options.get('structured') is not False
                paths = ['demo', 'demo/command_definitions', 'demo/summary.yml'] if structured else ['demo.module.yml']
                self.assertEqual([str(Path(c['path']).relative_to(root)) for c in plan], paths)
                self.assertEqual(list(root.iterdir()), [])
                self.call('my $p=Neurospaces::Tester::Authoring::module_plan($a->[0], "demo", "Demo", $a->[1]); '
                          'Neurospaces::KnowledgeAuthoring::apply_plan($p);', [tmp, options])
                data = yaml.safe_load((root / paths[-1]).read_text())
                self.assertEqual(data['name'], paths[-1])
                self.assertEqual('command_definitions' in data, not structured)
                if structured:
                    self.assertTrue((root / 'demo/command_definitions').is_dir())
                self.assertEqual(json.loads(self.call('print encode_json(Neurospaces::Tester::Authoring::validate_file($a, 1));',
                                                      str(root / paths[-1]))), [])

    def test_native_module_create_layout_and_preview(self):
        engine = str(ROOT / 'bin/vigilia')
        check = subprocess.run([engine, 'module-create', '--help'], cwd=ROOT,
                               text=True, capture_output=True)
        if check.returncode and "Can't locate " in check.stderr and 'in @INC' in check.stderr:
            self.skipTest('native Vigilia dependency not installed: ' + check.stderr.splitlines()[0])
        self.assertEqual(check.returncode, 0, check.stderr)
        self.assertIn('--standalone', check.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / 'vigilia/specifications'
            library.mkdir(parents=True)
            (root / 'vigilia.config').write_text(
                "return {core_directory => './', description => 'Authoring test', "
                "package => {name => 'authoring-test', version => 'demo'}};\n")

            def create(name, *options):
                return subprocess.run([engine, 'module-create', name, 'Example', *options],
                                      cwd=root, text=True, capture_output=True)

            for name, options, structured in [('default', [], True),
                                              ('explicit', ['--file-structured'], True),
                                              ('standalone', ['--standalone'], False),
                                              ('legacy', ['--no-file-structured'], False)]:
                result = create(name, *options, '--preview')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse((library / name).exists())
                self.assertFalse((library / (name + '.module.yml')).exists())
                result = create(name, *options)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((library / name / 'summary.yml').is_file(), structured)
                self.assertEqual((library / name / 'command_definitions').is_dir(), structured)
                self.assertEqual((library / (name + '.module.yml')).is_file(), not structured)
            result = create('conflict', '--file-structured', '--standalone')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Choose only one', result.stderr)
            self.assertFalse((library / 'conflict').exists())
            self.assertFalse((library / 'conflict.module.yml').exists())

    def test_create_add_and_update_both_formats(self):
        import yaml
        for structured in (False, True):
            with self.subTest(structured=structured), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.call('my $p=Neurospaces::Tester::Authoring::module_plan($a->[0], "demo", "Demo", {structured=>$a->[1]}); '
                          'Neurospaces::KnowledgeAuthoring::apply_plan($p);', [tmp, structured])
                self.call('my $s=Neurospaces::Tester::Authoring::build_command("false", "demo", {exact=>"---hello", exit_code=>1, requirements=>["REQ-1"]}); '
                          'my $p=Neurospaces::Tester::Authoring::command_plan($a, "demo", $s); Neurospaces::KnowledgeAuthoring::apply_plan($p);', tmp)
                file = next((root / 'demo/command_definitions').glob('*.yml')) if structured else root / 'demo.module.yml'
                data = yaml.safe_load(file.read_text())
                test = data['command_tests'][0] if structured else data['command_definitions'][0]['command_tests'][0]
                self.assertEqual(test['read'], {'exact': '---hello'})
                self.assertEqual(test['exit_code'], 1)
                self.call('my $p=Neurospaces::Tester::Authoring::update_plan($a, "demo", "false", 1, {exact=>"--new"}); '
                          'Neurospaces::KnowledgeAuthoring::apply_plan($p);', tmp)
                data = yaml.safe_load(file.read_text())
                test = data['command_tests'][0] if structured else data['command_definitions'][0]['command_tests'][0]
                self.assertEqual(test['read'], {'exact': '--new'})
                self.assertEqual(test['requirements'], ['REQ-1'])
                self.assertEqual(test['exit_code'], 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)

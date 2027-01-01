#!/usr/bin/env python3
"""Opt-in real-transport replay; no network/image provisioning by default."""
import importlib.util
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import time
import unittest
import uuid

SPEC = importlib.util.spec_from_file_location('exporter', Path(__file__).with_name('test-workflow-export-sh.py'))
EXPORT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EXPORT)


def run(args, **kw):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=30, **kw).stdout


class RealTransportTests(unittest.TestCase):
    def replay(self, prefix, directory, env=None):
        roles = {'target': {'number': 1}}
        records = [EXPORT.record('mkdir -p "a b"', role='target', remote_prefix=prefix),
                   EXPORT.record('cd "a b"', role='target', remote_prefix=prefix),
                   EXPORT.record('printf \'%s\' "O\'Brien $((2+3))" > result',
                                 role='target', remote_prefix=prefix)]
        script = EXPORT.render(records, roles=roles, options={'option_export_role': '0'})
        result = EXPORT.replay(script, directory, '--dry-run', env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = EXPORT.replay(script, directory, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)

    def container(self, engine, image):
        # Never pull an image, mount the host, or grant extra privileges.
        name = 'wv-export-test-' + uuid.uuid4().hex
        run([engine, 'image', 'inspect', image])
        try:
            run([engine, 'run', '--pull=never', '--network=none', '--name', name,
                 '-d', '--entrypoint', 'bash', image, '-c', 'cd /tmp && exec sleep 120'])
            with tempfile.TemporaryDirectory() as tmp:
                self.replay(f'{engine} exec -w /tmp {name}', tmp)
                self.assertEqual(run([engine, 'exec', name, 'cat', '/tmp/a b/result']), "O'Brien 5")
        finally:
            subprocess.run([engine, 'rm', '-f', name], capture_output=True, timeout=30)

    @unittest.skipUnless(os.environ.get('WV_EXPORT_DOCKER_IMAGE'), 'set WV_EXPORT_DOCKER_IMAGE to a local Bash image')
    def test_docker(self):
        self.container('docker', os.environ['WV_EXPORT_DOCKER_IMAGE'])

    @unittest.skipUnless(os.environ.get('WV_EXPORT_PODMAN_IMAGE'), 'set WV_EXPORT_PODMAN_IMAGE to a local Bash image')
    def test_podman(self):
        self.container('podman', os.environ['WV_EXPORT_PODMAN_IMAGE'])

    @unittest.skipUnless(os.environ.get('WV_EXPORT_SSH_DESTINATION'), 'set WV_EXPORT_SSH_DESTINATION to a dedicated test host')
    def test_ssh(self):
        host = os.environ['WV_EXPORT_SSH_DESTINATION']
        self.assertRegex(host, r'\A(?:[A-Za-z0-9_][A-Za-z0-9_.-]*@)?[A-Za-z0-9][A-Za-z0-9_.-]*\Z')
        ssh = ['ssh', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=10', host]
        remote = run(ssh + ['mktemp -d /tmp/wv-export.XXXXXXXX']).strip()
        self.assertRegex(remote, r'\A/tmp/wv-export\.[A-Za-z0-9]+\Z')
        try:
            prefix = shlex.join(ssh)
            with tempfile.TemporaryDirectory() as tmp:
                records = [EXPORT.record('cd ' + shlex.quote(remote), remote_prefix=prefix),
                           EXPORT.record('printf \'%s\' "O\'Brien" > result', remote_prefix=prefix)]
                script = EXPORT.render(records, options={'option_export_role': '0'})
                result = EXPORT.replay(script, tmp, '--dry-run')
                self.assertEqual(result.returncode, 0, result.stderr)
                run(ssh + ['test ! -e ' + shlex.quote(remote + '/result')])
                result = EXPORT.replay(script, tmp)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(run(ssh + ['cat ' + shlex.quote(remote + '/result')]), "O'Brien")
        finally:
            run(ssh + ['rm -rf -- ' + shlex.quote(remote)])

    @unittest.skipUnless(os.environ.get('WV_EXPORT_TMUX') == '1', 'set WV_EXPORT_TMUX=1 for an isolated tmux server')
    def test_tmux(self):
        with tempfile.TemporaryDirectory(prefix='wv-tmux-') as tmp:
            env = dict(os.environ, TMUX_TMPDIR=tmp)
            env.pop('TMUX', None)
            run(['tmux', '-f', '/dev/null', 'new-session', '-d', '-s', 'wv-export', '-c', tmp, 'bash --noprofile --norc'], env=env)
            try:
                self.replay('tmux send-keys -t wv-export', tmp, env)
                result = Path(tmp) / 'a b/result'
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if result.exists() and result.read_text() == "O'Brien 5":
                        break
                    time.sleep(.1)
                self.assertEqual(result.read_text(), "O'Brien 5")
            finally:
                run(['tmux', 'kill-server'], env=env)


if __name__ == '__main__':
    unittest.main(verbosity=2)

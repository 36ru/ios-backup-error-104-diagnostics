"""Tests for the diagnostic analyzer; all paths are synthetic."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import stat

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'analyze-backup.py'
spec = importlib.util.spec_from_file_location('analyze_backup', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

SOURCE = '/.b/1/Media/DCIM/100APPLE/EXAMPLE.MOV'
FILE_ID = 'a' * 40
DEST = '/tmp/example-backup/Snapshot/aa/' + FILE_ID


def remote(source=SOURCE, destination=DEST, code='0x0c', message='Input/output error (5)'):
    return f'[REMOTE_MESSAGE] source={source} destination={destination} last_code={code} message={message}\n'


class AnalyzeTests(unittest.TestCase):
    def test_empty(self):
        report = module.analyze([])
        for key in ('file_begin_events', 'file_end_events', 'remote_messages', 'malformed_events', 'unique_affected_paths'):
            self.assertEqual(report[key], 0)
        self.assertEqual(report['findings'], [])

    def test_successful_transfer(self):
        report = module.analyze([
            f'[FILE_BEGIN] source={SOURCE} destination={DEST}\n',
            f'[FILE_END] source={SOURCE} destination={DEST} code=0x00 last_code=0x0c\n',
        ])
        self.assertEqual(report['file_begin_events'], 1)
        self.assertEqual(report['file_end_events'], 1)
        self.assertEqual(report['completion_codes'], {'0x00 / 0x0c': 1})
        self.assertEqual(report['unique_affected_paths'], 0)

    def test_io_error_after_file_data(self):
        report = module.analyze([remote()])
        self.assertEqual(report['unique_affected_paths'], 1)
        item = report['findings'][0]
        self.assertEqual(item['source'], SOURCE)
        self.assertEqual(item['destination'], DEST)
        self.assertEqual(item['file_id'], FILE_ID)
        self.assertEqual(item['classification'], 'suspected_error')
        self.assertEqual(item['occurrences'], 1)

    def test_multiple_paths(self):
        report = module.analyze([remote(), remote(source=SOURCE + '.other')])
        self.assertEqual(report['unique_affected_paths'], 2)

    def test_duplicate(self):
        report = module.analyze([remote(), remote()])
        self.assertEqual(report['remote_messages'], 2)
        self.assertEqual(len(report['findings']), 1)
        self.assertEqual(report['findings'][0]['occurrences'], 2)

    def test_normal_terminators(self):
        report = module.analyze([remote(message=''), remote(message='Success')])
        self.assertEqual(report['remote_messages'], 2)
        self.assertEqual(report['findings'], [])

    def test_unknown_message_requires_review(self):
        report = module.analyze([remote(code='0x00', message='Unexpected status')])
        self.assertEqual(report['findings'][0]['classification'], 'review_required')

    def test_malformed_records(self):
        report = module.analyze(['[REMOTE_MESSAGE] invalid\n', '[FILE_END] invalid\n', 'ordinary text\n'])
        self.assertEqual(report['malformed_events'], 2)
        self.assertEqual(report['findings'], [])

    def test_spaces_in_paths(self):
        report = module.analyze([remote(source='/example path/file.mov', destination='/backup path/' + FILE_ID)])
        self.assertEqual(report['findings'][0]['source'], '/example path/file.mov')
        self.assertEqual(report['findings'][0]['file_id'], FILE_ID)


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)

    def test_json_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / 'input.txt'
            output = Path(directory) / 'report.json'
            log.write_text(remote(), encoding='utf-8')
            result = self.run_cli(log, '--json', output)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('unique_affected_paths: 1', result.stdout)
            report = json.loads(output.read_text(encoding='utf-8'))
            self.assertEqual(report['unique_affected_paths'], 1)
            self.assertEqual(stat.S_IMODE(output.stat().st_mode) & 0o077, 0)
            original = output.read_bytes()
            result = self.run_cli(log, '--json', output)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(output.read_bytes(), original)

    def test_missing_log(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_cli(Path(directory) / 'missing.txt')
            self.assertEqual(result.returncode, 2)
            self.assertIn('Error:', result.stderr)


if __name__ == '__main__':
    unittest.main()

#!/usr/bin/env python3
"""Summarize diagnostic events from the patched idevicebackup2 client."""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

REMOTE = re.compile(r'^\[REMOTE_MESSAGE\] source=(.*?) destination=(.*?) last_code=(0x[0-9a-fA-F]+) message=(.*)$')
END = re.compile(r'^\[FILE_END\] .* code=(0x[0-9a-fA-F]+) last_code=(0x[0-9a-fA-F]+)$')
ERROR = re.compile(r'input/output error|permission denied|no such file|read error|write error|failed|error|denied', re.I)


def analyze(lines):
    begins = ends = remote_count = malformed = 0
    codes = Counter()
    findings = {}
    for raw in lines:
        line = raw.rstrip('\r\n')
        if line.startswith('[FILE_BEGIN] '):
            begins += 1
        elif line.startswith('[FILE_END] '):
            ends += 1
            match = END.match(line)
            if match:
                codes[f'{match[1]} / {match[2]}'] += 1
            else:
                malformed += 1
        elif line.startswith('[REMOTE_MESSAGE] '):
            remote_count += 1
            match = REMOTE.match(line)
            if not match:
                malformed += 1
                continue
            source, destination, last_code, message = match.groups()
            # Remote messages can also be normal transfer terminators.
            # A nonempty explicit error remains noteworthy after FILE_DATA.
            if not ERROR.search(message) and last_code.lower() == '0x0c':
                continue
            if not message.strip() and last_code.lower() == '0x0c':
                continue
            key = (source, destination, last_code, message)
            if key not in findings:
                name = destination.rsplit('/', 1)[-1]
                findings[key] = dict(source=source, destination=destination,
                    file_id=name if re.fullmatch(r'[0-9a-fA-F]{40}', name) else None,
                    last_code=last_code, message=message, occurrences=0,
                    classification='suspected_error' if ERROR.search(message) else 'review_required')
            findings[key]['occurrences'] += 1
    return dict(file_begin_events=begins, file_end_events=ends,
                remote_messages=remote_count, malformed_events=malformed,
                completion_codes=dict(sorted(codes.items())),
                unique_affected_paths=len({item['source'] for item in findings.values()}),
                findings=list(findings.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path, help='Diagnostic stderr log')
    parser.add_argument('--json', type=Path, metavar='PATH', help='Write a private JSON report (new file only)')
    args = parser.parse_args()
    try:
        with args.log.open(encoding='utf-8', errors='replace') as stream:
            report = analyze(stream)
        if args.json:
            import os
            fd = os.open(args.json, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as output:
                json.dump(report, output, ensure_ascii=False, indent=2)
                output.write('\n')
    except OSError as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 2
    print('=== iOS backup diagnostics ===')
    for key in ('file_begin_events', 'file_end_events', 'remote_messages', 'malformed_events', 'unique_affected_paths'):
        print(f'{key}: {report[key]}')
    print('\nCompletion codes (code / last_code):')
    for key, count in report['completion_codes'].items():
        print(f'  {key}: {count}')
    for item in report['findings']:
        print(f"\n[{item['classification']}] {item['message']}")
        print(f"  Source: {item['source']}")
        print(f"  Destination: {item['destination']}")
        print(f"  File ID: {item['file_id'] or '-'}")
        print(f"  Occurrences: {item['occurrences']}")
    print('\nNo automatic repair is performed. Absence of findings does not prove backup success.')
    print('Keep this report private: it may contain personal paths and device identifiers.')
    return 0


if __name__ == '__main__':
    sys.exit(main())

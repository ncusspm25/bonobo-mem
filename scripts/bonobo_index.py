"""Bounded, deterministic memory index. Startup failures are deliberately silent."""
import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_ARCHIVE = Path.home() / '.bonobo_mem' / 'records'


class QuietParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def clean(value):
    value = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', value)
    return ' '.join(''.join(c for c in value if c.isprintable() or c.isspace()).split())


def index(archive, cwd, limit):
    candidates = {}
    for directory in (archive, cwd):
        for pattern in ('RECORD_*.md', 'HANDOFF_*.md'):
            for path in directory.glob(pattern):
                try:
                    if path.is_symlink() or not path.is_file():
                        continue
                    candidates[path.resolve()] = path.stat().st_mtime_ns
                except OSError:
                    continue
    rows = []
    for path in sorted(candidates, key=lambda p: (-candidates[p], str(p))):
        try:
            with path.open(encoding='utf-8-sig', errors='replace') as stream:
                lines = stream.read(8192).splitlines()
            title = next((s[2:] for s in lines if s.startswith('# ')), path.stem)
            summary = next((s.split(':', 1)[1] for s in lines if s.startswith('summary:')), title)
            kind = 'HANDOFF' if path.name.startswith('HANDOFF_') else 'RECORD'
            rows.append(f'[{kind}] {clean(str(path))} | {clean(summary)[:180]}')
            if len(rows) >= limit:
                break
        except OSError:
            continue
    return '\n'.join(rows)


def main():
    parser = QuietParser(add_help=False)
    parser.add_argument('--archive', type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument('--cwd', type=Path, default=Path.cwd())
    parser.add_argument('--limit', type=int, default=5)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--hook', action='store_true')
    args = parser.parse_args()
    if args.hook:
        payload = json.loads(sys.stdin.read(65536) or '{}')
        args.cwd = Path(payload.get('cwd') or args.cwd)
    output = index(args.archive, args.cwd, max(1, min(args.limit, 20)))
    if output:
        if args.json:
            output = json.dumps({'hookSpecificOutput': {
                'hookEventName': 'SessionStart', 'additionalContext': output}}, ensure_ascii=False)
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        print(output)


if __name__ == '__main__':
    try:
        main()
    except BaseException:
        pass

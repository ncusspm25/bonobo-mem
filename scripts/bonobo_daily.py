"""Archive explicit pending snapshots without invoking an LLM or reading chat logs."""
import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path


def archive_pending(archive, pending, now=None):
    now = now or datetime.now().astimezone()
    archive.mkdir(parents=True, exist_ok=True)
    records = list(archive.glob('RECORD_*.md'))
    latest = max((p.stat().st_mtime for p in records), default=0)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    if latest >= midnight or latest >= (now - timedelta(hours=12)).timestamp():
        return {'status': 'skipped_recent_record', 'created': 0}
    created = 0
    for source in sorted(pending.glob('*.md')):
        if source.is_symlink() or not source.is_file():
            continue
        data = source.read_bytes()
        if not data.strip():
            continue
        digest = hashlib.sha256(data).hexdigest()
        target = archive / f'RECORD_pending_{digest}.md'
        # Exclusive creation makes concurrent scheduler runs and retries safe.
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=archive, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temporary, target)
            created += 1
        except FileExistsError:
            if target.read_bytes() != data:
                raise RuntimeError(f'Incomplete or conflicting archive: {target}')
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return {'status': 'archived' if created else 'no_new_snapshots', 'created': created}


def main():
    root = Path.home() / '.bonobo_mem'
    parser = argparse.ArgumentParser(
        description='Archive pending Bonobo-mem snapshots with SHA-256 deduplication.'
    )
    parser.add_argument('--archive', type=Path, default=root / 'records')
    parser.add_argument('--pending', type=Path, default=root / 'pending')
    parser.add_argument('--status-file', type=Path)
    args = parser.parse_args()
    result = archive_pending(args.archive, args.pending)
    result['ran_at'] = datetime.now().astimezone().isoformat()
    if args.status_file:
        temporary = args.status_file.with_suffix(f'.{os.getpid()}.tmp')
        temporary.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
        temporary.replace(args.status_file)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()

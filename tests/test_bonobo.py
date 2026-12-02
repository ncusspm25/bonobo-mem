#!/usr/bin/env python3
"""Portable verification suite for Bonobo-mem (zero external dependencies)."""
import ast
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / 'scripts'
INDEX_SCRIPT = SCRIPTS_DIR / 'bonobo_index.py'
DAILY_SCRIPT = SCRIPTS_DIR / 'bonobo_daily.py'
INSTALL_SCRIPT = SCRIPTS_DIR / 'install.py'


def run_index(*args, payload=None):
    result = subprocess.run(
        [sys.executable, str(INDEX_SCRIPT), *map(str, args)],
        input=payload,
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 0 and result.stderr == b'', (
        f'Expected rc=0 and empty stderr, got rc={result.returncode}, stderr={result.stderr!r}'
    )
    return result.stdout


def test_syntax():
    for path in (INDEX_SCRIPT, DAILY_SCRIPT, INSTALL_SCRIPT):
        ast.parse(path.read_text(encoding='utf-8'))
    print('PASS  syntax_check (bonobo_index.py, bonobo_daily.py, install.py)')


def test_index_and_daily():
    with tempfile.TemporaryDirectory(prefix='bonobo-test-') as temporary:
        base = Path(temporary)
        archive = base / 'records'
        cwd = base / 'project'
        pending = base / 'pending'
        for folder in (archive, cwd, pending):
            folder.mkdir()

        # 1. Empty and nonexistent directories -> zero output, rc=0, zero stderr
        for location in (archive, base / 'absent'):
            assert run_index('--archive', location, '--cwd', cwd) == b''
            assert run_index('--archive', location, '--cwd', cwd, '--json') == b''
        print('PASS  empty_and_missing_dirs (stdout=0 bytes, stderr=0 bytes, rc=0)')

        # 2. Deterministic ordering, idempotency, and ANSI stripping
        (archive / 'RECORD_20260101_000001_test.md').write_text(
            '# Test\nsummary: archive item\n', encoding='utf-8'
        )
        (cwd / 'HANDOFF_20260101_000002_test.md').write_text(
            '# Handoff\nsummary: \x1b[31mnext step\x1b[0m\n', encoding='utf-8'
        )
        first = run_index('--archive', archive, '--cwd', cwd)
        second = run_index('--archive', archive, '--cwd', cwd)
        assert first == second, 'Index output must be deterministic across repeated runs'
        assert b'[HANDOFF]' in first and b'[RECORD]' in first
        assert b'\x1b' not in first, 'ANSI escape codes must be stripped'
        print('PASS  idempotent_and_ansi_clean (ESC_BYTES=0)')

        # 3. Hook JSON format and silent failure on bad input
        hooked = json.loads(
            run_index(
                '--archive', archive, '--hook', '--json',
                payload=json.dumps({'cwd': str(cwd)}).encode('utf-8'),
            )
        )
        assert hooked['hookSpecificOutput']['hookEventName'] == 'SessionStart'
        expected_ctx = first.decode('utf-8').replace('\r\n', '\n').rstrip('\n')
        assert hooked['hookSpecificOutput']['additionalContext'] == expected_ctx
        assert run_index('--hook', payload=b'not valid json') == b''
        assert run_index('--unknown-flag') == b''
        print('PASS  hook_json_and_silent_fail')

        # 4. Limit clamping (max 20)
        for idx in range(25):
            (archive / f'RECORD_20260102_{idx:06d}_bulk.md').write_text(
                f'# Bulk {idx}\nsummary: item {idx}\n', encoding='utf-8'
            )
        clamped = run_index('--archive', archive, '--cwd', cwd, '--limit', '99')
        lines = clamped.decode('utf-8').strip().splitlines()
        assert len(lines) == 20, f'Expected clamp to 20, got {len(lines)}'
        print('PASS  limit_clamping (capped at 20)')

        # 5. Daily pending archival: same-day skip, stale archive, SHA-256 dedup, 12h cross-midnight skip
        clean_archive = base / 'daily_records'
        clean_archive.mkdir()
        rec_file = clean_archive / 'RECORD_recent.md'
        rec_file.write_text('# Recent\nsummary: recent\n', encoding='utf-8')

        spec = importlib.util.spec_from_file_location('bonobo_daily', DAILY_SCRIPT)
        daily = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(daily)

        (pending / 'work_in_progress.md').write_text(
            '# Pending\nsummary: Test fixture\n', encoding='utf-8'
        )
        now = datetime.now().astimezone()
        assert daily.archive_pending(clean_archive, pending, now)['status'] == 'skipped_recent_record'

        old = (now - timedelta(days=2)).timestamp()
        os.utime(rec_file, (old, old))
        res_first = daily.archive_pending(clean_archive, pending, now)
        assert res_first['status'] == 'archived' and res_first['created'] == 1

        for p in clean_archive.glob('RECORD_*.md'):
            os.utime(p, (old, old))
        res_retry = daily.archive_pending(clean_archive, pending, now)
        assert res_retry['created'] == 0
        assert len(list(clean_archive.glob('RECORD_pending_*.md'))) == 1

        boundary = now.replace(hour=1, minute=0, second=0, microsecond=0)
        recent_cross_midnight = (boundary - timedelta(hours=2)).timestamp()
        os.utime(rec_file, (recent_cross_midnight, recent_cross_midnight))
        assert daily.archive_pending(clean_archive, pending, boundary)['status'] == 'skipped_recent_record'
        print('PASS  daily_archive_and_sha256_dedup')


def test_installer_lifecycle():
    with tempfile.TemporaryDirectory(prefix='bonobo-home-') as fake_home:
        home = Path(fake_home)
        (home / '.claude').mkdir()
        (home / '.codex').mkdir()

        # Dry-run creates nothing
        dry = subprocess.run(
            [sys.executable, str(INSTALL_SCRIPT), '--home', str(home), '--target', 'all', '--hooks', '--aliases', '--dry-run'],
            capture_output=True, text=True, timeout=15,
        )
        assert dry.returncode == 0, dry.stderr
        assert not (home / '.bonobo_mem').exists()

        # Real install into isolated fake HOME
        inst = subprocess.run(
            [sys.executable, str(INSTALL_SCRIPT), '--home', str(home), '--target', 'agents,claude,codex', '--hooks', '--aliases'],
            capture_output=True, text=True, timeout=15,
        )
        assert inst.returncode == 0, inst.stderr
        assert (home / '.bonobo_mem' / 'bonobo_index.py').exists()
        assert (home / '.agents' / 'skills' / 'bonobo-mem' / 'SKILL.md').exists()
        assert (home / '.claude' / 'skills' / 'handoff' / 'SKILL.md').exists()

        # Doctor passes
        doc = subprocess.run(
            [sys.executable, str(INSTALL_SCRIPT), '--home', str(home), '--doctor'],
            capture_output=True, text=True, timeout=15,
        )
        assert doc.returncode == 0, doc.stdout + doc.stderr

        # Place a user record and ensure uninstall preserves records/
        user_rec = home / '.bonobo_mem' / 'records' / 'RECORD_keep_me.md'
        user_rec.write_text('# Keep\nsummary: must survive uninstall\n', encoding='utf-8')
        uninst = subprocess.run(
            [sys.executable, str(INSTALL_SCRIPT), '--home', str(home), '--uninstall'],
            capture_output=True, text=True, timeout=15,
        )
        assert uninst.returncode == 0, uninst.stderr
        assert not (home / '.agents' / 'skills' / 'bonobo-mem').exists()
        assert user_rec.exists(), 'Uninstall must preserve user memory records!'
        print('PASS  installer_dry_run_install_doctor_uninstall')


if __name__ == '__main__':
    test_syntax()
    test_index_and_daily()
    test_installer_lifecycle()
    print('\nALL BONOBO-MEM TESTS PASSED')

#!/usr/bin/env python3
"""Cross-platform installer, doctor, and uninstaller for Bonobo-mem.

Installs runtime scripts into ~/.bonobo_mem/ and the canonical skill into
selected AI agent skill directories (~/.agents/skills, ~/.claude/skills,
~/.codex/skills, ~/.cursor/skills). Pure Python 3 standard library.
"""
import argparse
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_SRC = REPO_ROOT / 'scripts'
SKILL_SRC = REPO_ROOT / 'skills' / 'bonobo-mem'
ALIASES_SRC = REPO_ROOT / 'skills' / 'aliases'

HARNESS_TARGETS = {
    'agents': lambda home: home / '.agents' / 'skills',
    'claude': lambda home: home / '.claude' / 'skills',
    'codex': lambda home: home / '.codex' / 'skills',
    'cursor': lambda home: home / '.cursor' / 'skills',
}


def resolve_targets(home: Path, target_arg: str) -> list[tuple[str, Path]]:
    raw = [item.strip().lower() for item in target_arg.split(',') if item.strip()]
    if 'all' in raw:
        return [(name, fn(home)) for name, fn in HARNESS_TARGETS.items()]
    if 'auto' in raw or not raw:
        detected = []
        # Always include ~/.agents/skills (canonical cross-harness path: Antigravity / Codex / OpenCode)
        detected.append(('agents', HARNESS_TARGETS['agents'](home)))
        for name in ('claude', 'codex', 'cursor'):
            parent = HARNESS_TARGETS[name](home).parent
            if parent.exists():
                detected.append((name, HARNESS_TARGETS[name](home)))
        return detected
    resolved = []
    for name in raw:
        if name == 'antigravity':
            name = 'agents'
        if name not in HARNESS_TARGETS:
            raise ValueError(f'Unknown target: {name}. Choose from: auto, all, agents, claude, codex, cursor, antigravity')
        entry = (name, HARNESS_TARGETS[name](home))
        if entry not in resolved:
            resolved.append(entry)
    return resolved


def copy_tree(src: Path, dst: Path, dry_run: bool) -> None:
    if dry_run:
        print(f'[dry-run] copy {src} -> {dst}')
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def register_hook(config_path: Path, command: str, dry_run: bool) -> str:
    if config_path.exists():
        data = json.loads(config_path.read_text(encoding='utf-8-sig') or '{}')
    else:
        data = {}
    session_start = data.setdefault('hooks', {}).setdefault('SessionStart', [])
    for entry in session_start:
        for hook in entry.get('hooks', []):
            if 'bonobo_index.py' in hook.get('command', ''):
                return 'already_registered'
    session_start.append({'hooks': [{'type': 'command', 'command': command, 'timeout': 10}]})
    if dry_run:
        print(f'[dry-run] register SessionStart hook in {config_path}')
        return 'would_register'
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return 'registered'


def unregister_hook(config_path: Path, dry_run: bool) -> str:
    if not config_path.exists():
        return 'not_found'
    data = json.loads(config_path.read_text(encoding='utf-8-sig') or '{}')
    session_start = data.get('hooks', {}).get('SessionStart', [])
    kept = []
    removed = False
    for entry in session_start:
        hooks = [h for h in entry.get('hooks', []) if 'bonobo_index.py' not in h.get('command', '')]
        if len(hooks) != len(entry.get('hooks', [])):
            removed = True
        if hooks:
            new_entry = dict(entry)
            new_entry['hooks'] = hooks
            kept.append(new_entry)
    if not removed:
        return 'not_registered'
    data['hooks']['SessionStart'] = kept
    if dry_run:
        print(f'[dry-run] remove SessionStart hook from {config_path}')
        return 'would_remove'
    config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return 'removed'


def print_schedule_hint(home: Path) -> None:
    daily_script = home / '.bonobo_mem' / 'bonobo_daily.py'
    status_file = home / '.bonobo_mem' / 'daily-status.json'
    print('\n--- Daily 00:03 Pending Snapshot Archive Schedule ---')
    if platform.system() == 'Windows':
        print('Run in PowerShell to create a Windows Task Scheduler job:')
        print(
            f'schtasks /Create /TN "Bonobo-mem Daily Archive" /SC DAILY /ST 00:03 '
            f'/TR "\\"{sys.executable}\\" \\"{daily_script}\\" --status-file \\"{status_file}\\"" /F'
        )
    else:
        print('Add to your crontab (`crontab -e`):')
        print(f'3 0 * * * "{sys.executable}" "{daily_script}" --status-file "{status_file}" >/dev/null 2>&1')


def do_install(args) -> int:
    home = Path(args.home).expanduser().resolve()
    bonobo_root = home / '.bonobo_mem'
    targets = resolve_targets(home, args.target)

    print(f'Bonobo-mem Installer (home={home})')
    for subdir in ('records', 'pending'):
        folder = bonobo_root / subdir
        if args.dry_run:
            print(f'[dry-run] mkdir {folder}')
        else:
            folder.mkdir(parents=True, exist_ok=True)

    for script_name in ('bonobo_index.py', 'bonobo_daily.py'):
        src = SCRIPTS_SRC / script_name
        dst = bonobo_root / script_name
        if args.dry_run:
            print(f'[dry-run] copy {src} -> {dst}')
        else:
            shutil.copy2(src, dst)

    for name, skills_dir in targets:
        dst = skills_dir / 'bonobo-mem'
        copy_tree(SKILL_SRC, dst, args.dry_run)
        print(f'[ok] skill -> {dst} ({name})')
        if args.aliases and ALIASES_SRC.exists():
            for alias_dir in sorted(ALIASES_SRC.iterdir()):
                if alias_dir.is_dir():
                    alias_dst = skills_dir / alias_dir.name
                    copy_tree(alias_dir, alias_dst, args.dry_run)
                    print(f'[ok] alias -> {alias_dst} ({name})')

    if args.hooks:
        index_script = bonobo_root / 'bonobo_index.py'
        command = f'"{sys.executable}" "{index_script}" --hook --json'
        hook_files = []
        target_names = {name for name, _ in targets}
        if 'claude' in target_names or (home / '.claude').exists():
            hook_files.append(home / '.claude' / 'settings.json')
        if 'codex' in target_names or (home / '.codex').exists():
            hook_files.append(home / '.codex' / 'hooks.json')
        for hook_file in hook_files:
            state = register_hook(hook_file, command, args.dry_run)
            print(f'[ok] hook ({state}) -> {hook_file}')

    if args.schedule_hint:
        print_schedule_hint(home)

    print('\nDone! Start a new agent session and try `/bonobo-mem list` or `/bonobo-mem save <topic>`.')
    return 0


def do_uninstall(args) -> int:
    home = Path(args.home).expanduser().resolve()
    bonobo_root = home / '.bonobo_mem'
    print(f'Bonobo-mem Uninstaller (home={home})')
    print('Note: Your memory archive (~/.bonobo_mem/records and pending) is preserved.')

    for name, fn in HARNESS_TARGETS.items():
        skills_dir = fn(home)
        for skill_name in ('bonobo-mem', 'handoff', 'all-mem-session', 'project-memory'):
            target = skills_dir / skill_name
            if target.exists():
                if args.dry_run:
                    print(f'[dry-run] remove {target}')
                else:
                    shutil.rmtree(target)
                    print(f'[removed] {target}')

    for script_name in ('bonobo_index.py', 'bonobo_daily.py'):
        target = bonobo_root / script_name
        if target.exists():
            if args.dry_run:
                print(f'[dry-run] remove {target}')
            else:
                target.unlink()
                print(f'[removed] {target}')

    for hook_file in (home / '.claude' / 'settings.json', home / '.codex' / 'hooks.json'):
        state = unregister_hook(hook_file, args.dry_run)
        if state in ('removed', 'would_remove'):
            print(f'[{state}] SessionStart hook in {hook_file}')
    return 0


def do_doctor(args) -> int:
    home = Path(args.home).expanduser().resolve()
    bonobo_root = home / '.bonobo_mem'
    ok = True
    print(f'Bonobo-mem Doctor (home={home})')
    for req in (bonobo_root / 'bonobo_index.py', bonobo_root / 'bonobo_daily.py', bonobo_root / 'records', bonobo_root / 'pending'):
        exists = req.exists()
        print(f'  [{"PASS" if exists else "MISS"}] {req}')
        ok = ok and exists

    installed_skills = []
    for name, fn in HARNESS_TARGETS.items():
        skill_md = fn(home) / 'bonobo-mem' / 'SKILL.md'
        if skill_md.exists():
            installed_skills.append(f'{name}: {skill_md}')
    print(f'  [{"PASS" if installed_skills else "MISS"}] Installed SKILL.md copies: {len(installed_skills)}')
    for item in installed_skills:
        print(f'         - {item}')
    if not installed_skills:
        ok = False

    index_script = bonobo_root / 'bonobo_index.py'
    if index_script.exists():
        res = subprocess.run(
            [sys.executable, str(index_script), '--cwd', str(home)],
            capture_output=True, text=True, timeout=10,
        )
        run_ok = res.returncode == 0 and res.stderr == ''
        print(f'  [{"PASS" if run_ok else "FAIL"}] Smoke run bonobo_index.py (rc={res.returncode})')
        ok = ok and run_ok

    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description='Install, verify, or uninstall Bonobo-mem.')
    parser.add_argument('--home', default='~', help='Target user home directory (default: ~)')
    parser.add_argument(
        '--target', default='auto',
        help='Comma-separated targets: auto, all, agents, claude, codex, cursor, antigravity (default: auto)',
    )
    parser.add_argument('--hooks', action='store_true', help='Register SessionStart hook for Claude Code / Codex')
    parser.add_argument('--aliases', action='store_true', help='Install compatibility alias skills (handoff, all-mem-session, project-memory)')
    parser.add_argument('--schedule-hint', action='store_true', help='Print OS command to schedule the 00:03 daily archive')
    parser.add_argument('--dry-run', action='store_true', help='Preview actions without modifying any files')
    parser.add_argument('--doctor', action='store_true', help='Check existing installation health')
    parser.add_argument('--uninstall', action='store_true', help='Remove installed skills, scripts, and hooks (keeps records/)')
    args = parser.parse_args()

    if args.doctor:
        return do_doctor(args)
    if args.uninstall:
        return do_uninstall(args)
    return do_install(args)


if __name__ == '__main__':
    raise SystemExit(main())

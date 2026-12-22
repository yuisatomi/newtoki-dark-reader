"""Daily deployment backup and Chromium component retention. Default is dry run."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

BACKUPS = Path('/var/backups/reader-auto')
REPORT = Path('/var/lib/reader-maintenance/latest.json')


def prune(folder, pattern, age, key, apply, eligible=lambda p: True):
    if folder.resolve() != folder or not folder.is_dir():
        return 0
    entries = [p for p in folder.iterdir() if re.fullmatch(pattern, p.name)
               and not p.is_symlink() and p.is_dir() and not p.is_mount()
               and p.stat().st_uid == os.geteuid() and eligible(p)]
    cutoff = time.time() - age * 86400
    removed = 0
    for path in sorted(entries, key=key, reverse=True)[3:]:
        if path.stat().st_mtime >= cutoff:
            continue
        print('remove' if apply else 'candidate', path, file=sys.stderr)
        if apply:
            shutil.rmtree(path)
            removed += 1
    return removed


def backups(apply):
    # Only explicitly completed deployments count towards the last three.
    def completed(p):
        return (p / '.complete').is_file() and not (p / '.keep').exists()
    return prune(BACKUPS, r'deploy-[0-9]{14}-[a-f0-9]{7,40}', 1,
                 lambda p: p.name, apply, completed)


def main():
    apply = sys.argv[1:] == ['--apply']
    if os.geteuid() != 0:
        profile = Path('/var/lib/reader-sync/browser-profile')
        print(sum(prune(profile / name, r'\d+(?:\.\d+)*', 7,
                        lambda p: tuple(map(int, p.name.split('.'))), apply)
                  for name in ('CertificateRevocation', 'WasmTtsEngine')))
        return
    before = shutil.disk_usage('/').free
    removed = backups(apply)
    removed += int(subprocess.check_output(['/usr/sbin/runuser', '-u', 'reader-sync', '--',
                                           '/usr/bin/python3', '-I', str(Path(__file__).resolve()), *sys.argv[1:]]))
    result = dict(timestamp=int(time.time()), before=before, after=shutil.disk_usage('/').free, removed=removed)
    print(result)
    if apply:
        temp = REPORT.with_suffix('.tmp')
        temp.write_text(json.dumps(result), encoding='utf-8')
        temp.chmod(0o644)
        temp.replace(REPORT)


if __name__ == '__main__':
    main()

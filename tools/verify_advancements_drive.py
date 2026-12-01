#!/usr/bin/env python3
"""Compare public Drive advancement files with the checked-out project on Actions."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tempfile
import traceback

import gdown

ROOT = Path('src/main/resources/data/zitraksmode/advancements')
EXPECTED_FOLDERS = sorted(p.name for p in ROOT.iterdir() if p.is_dir())
MANIFEST = Path('inventory/advancement-recipe-drive-md5.txt')
REPORT = Path('inventory/advancement-drive-audit.json')


def digest(path):
    return hashlib.md5(path.read_bytes()).hexdigest()


def main():
    report = {'scope': str(ROOT), 'drive_root_id': '1O2EY_nfNBUJpnxMkPNZX8qWF6Y5kH1l9',
              'method': 'Public Drive file bytes; recipes use Drive API MD5 manifest',
              'listing_complete': False, 'download_failures': [], 'missing': [],
              'different': [], 'extra_local': []}
    try:
        files = gdown.download_folder(id=report['drive_root_id'], skip_download=True,
                                      remaining_ok=True, quiet=True)
        if files is None:
            raise RuntimeError('Drive folder listing failed')
        listed = {}
        for item in files:
            path = PurePosixPath(item.path)
            if path.is_absolute() or '..' in path.parts:
                raise RuntimeError(f'Unsafe Drive path: {path}')
            name = path.as_posix()
            if name in listed:
                raise RuntimeError(f'Duplicate Drive path: {name}')
            listed[name] = item.id
        folders = sorted({p.split('/')[0] for p in listed if '/' in p})
        if folders != EXPECTED_FOLDERS:
            raise RuntimeError(f'Drive/local folders differ: {folders!r} vs {EXPECTED_FOLDERS!r}')
        for folder in folders:
            count = sum(name.startswith(folder + '/') for name in listed)
            if folder != 'recipes' and count >= 50:
                raise RuntimeError(f'Possibly truncated Drive folder listing: {folder}')
        expected = {}
        for line in MANIFEST.read_text().splitlines():
            checksum, name = line.split('  ', 1)
            if '/' in name or name in ('', '.', '..'):
                raise RuntimeError(f'Unsafe recipe name: {name}')
            name = 'recipes/' + name
            if name in expected:
                raise RuntimeError(f'Duplicate recipe: {name}')
            expected[name] = checksum
        if len(expected) != 61:
            raise RuntimeError('Recipe manifest is incomplete')
        nonrecipes = {name: id_ for name, id_ in listed.items() if not name.startswith('recipes/')}
        if 'root.json' not in nonrecipes:
            raise RuntimeError('root.json is missing from Drive listing')
        report.update(listing_complete=True, recipe_manifest_count=len(expected),
                      nonrecipe_listing_count=len(nonrecipes),
                      listed_recipe_count=len(listed)-len(nonrecipes))
        local = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file()}
        drive_paths = set(nonrecipes) | set(expected)
        report['missing'] = sorted(drive_paths - local)
        report['extra_local'] = sorted(local - drive_paths)
        for name, checksum in expected.items():
            if name in local and digest(ROOT / name) != checksum:
                report['different'].append(name)
        def compare(item):
            name, id_ = item
            try:
                if name not in local:
                    return None
                with tempfile.NamedTemporaryFile(delete=False) as temp:
                    target = temp.name
                try:
                    if not gdown.download(id=id_, output=target, quiet=True, use_cookies=False):
                        return ('failed', name)
                    if digest(Path(target)) != digest(ROOT / name):
                        return ('different', name)
                finally:
                    os.unlink(target)
            except Exception as exc:
                return ('failed', name + ': ' + str(exc))
            return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            for result in executor.map(compare, nonrecipes.items()):
                if result:
                    report['download_failures' if result[0] == 'failed' else 'different'].append(result[1])
        report['different'].sort()
        report['download_failures'].sort()
        report['drive_count'] = len(drive_paths)
        report['local_count'] = len(local)
    except Exception as exc:
        report['error'] = str(exc)
        traceback.print_exc()
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report['listing_complete'] or report.get('error') or report['download_failures']:
        raise SystemExit(1)
    if report['missing'] or report['different'] or report['extra_local']:
        raise SystemExit(2)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Compare visible Drive src files to the Git checkout, detecting partial listings."""
import concurrent.futures
import hashlib
import importlib
import json
import os
from pathlib import Path, PurePosixPath
import tempfile
import traceback

import gdown

FOLDER_ID = '1UWa7JdJSkv0cxwMijiR2LKSmIMY6VqBH'
ROOT = Path('src')
REPORT = Path('inventory/source-drive-audit.json')


def md5(path):
    h = hashlib.md5()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def main():
    result = {'scope': 'src', 'drive_root_id': FOLDER_ID,
              'listing_complete': False, 'truncated_folders': [],
              'missing_local': [], 'different': [], 'unverified_local': [],
              'extra_local': [], 'download_failures': []}
    try:
        module = importlib.import_module('gdown.download_folder')
        session = module._get_session(proxy=None, use_cookies=False, user_agent='Mozilla/5.0')
        ok, root = module._download_and_parse_google_drive_link(
            session, 'https://drive.google.com/drive/folders/' + FOLDER_ID,
            quiet=True, remaining_ok=True)
        if not ok or root is None:
            raise RuntimeError('Drive folder listing failed')
        files = {}
        folders = {}
        def walk(node, parent):
            if len(node.children) >= module.MAX_NUMBER_FILES:
                result['truncated_folders'].append(parent.as_posix())
            folders[parent.as_posix()] = node.id
            seen = set()
            for child in node.children:
                name = child.name
                if name in seen or name in ('', '.', '..') or '/' in name or '\\' in name:
                    raise RuntimeError(f'Invalid or duplicate name in {parent}: {name!r}')
                seen.add(name)
                path = parent / name
                if child.is_folder():
                    walk(child, path)
                else:
                    files[path.as_posix()] = child.id
        walk(root, PurePosixPath('src'))
        local = {p.as_posix() for p in ROOT.rglob('*') if p.is_file()}
        drive = set(files)
        result['drive_listed_count'] = len(drive)
        result['local_count'] = len(local)
        result['folder_count'] = len(folders)
        result['truncated_folders'].sort()
        result['listing_complete'] = not result['truncated_folders']
        result['missing_local'] = sorted(drive - local)
        for name in sorted(local - drive):
            # A truncated listing can hide entire subfolders, not just direct files.
            if any(name.startswith(folder + '/') for folder in result['truncated_folders']):
                result['unverified_local'].append(name)
            else:
                result['extra_local'].append(name)
        def compare(item):
            path, file_id = item
            if path not in local:
                return None
            try:
                with tempfile.NamedTemporaryFile(delete=False) as f:
                    target = f.name
                try:
                    if not gdown.download(id=file_id, output=target, quiet=True, use_cookies=False):
                        return ('failure', path)
                    if md5(Path(target)) != md5(Path(path)):
                        return ('different', path)
                finally:
                    os.unlink(target)
            except Exception as exc:
                return ('failure', f'{path}: {exc}')
            return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
            for comparison in executor.map(compare, files.items()):
                if comparison:
                    key = 'different' if comparison[0] == 'different' else 'download_failures'
                    result[key].append(comparison[1])
        result['different'].sort()
        result['download_failures'].sort()
        result['compared_count'] = len(drive & local) - len(result['download_failures'])
    except Exception as exc:
        result['error'] = str(exc)
        traceback.print_exc()
    REPORT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: v if not isinstance(v, list) else len(v) for k, v in result.items()}, ensure_ascii=False))
    if result.get('error') or not result['listing_complete'] or result['download_failures']:
        raise SystemExit(1)
    if result['missing_local'] or result['different'] or result['extra_local']:
        raise SystemExit(2)


if __name__ == '__main__':
    main()

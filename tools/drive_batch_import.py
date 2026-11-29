#!/usr/bin/env python3
"""Import a Google Drive folder into the current Git checkout in bounded batches.

Uses the caller's local Application Default Credentials (Drive read-only scope).
Requires google-api-python-client, google-auth and google-auth-httplib2. No
credentials are read from, or sent through, chat. Never overwrites differing
local files; skips unsupported, unsafe and oversized files. See --help.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

FOLDER = "application/vnd.google-apps.folder"
SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
LOCAL = threading.local()


def git(*args: str, cwd: Path, capture: bool = False) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, check=True, text=True,
                            stdout=subprocess.PIPE if capture else None)
    return result.stdout.strip() if capture else ""


def service():
    # httplib2 transports are not thread-safe; each worker gets its own client.
    if not hasattr(LOCAL, "drive"):
        import google.auth
        from googleapiclient.discovery import build
        credentials, _ = google.auth.default(scopes=SCOPES)
        LOCAL.drive = build("drive", "v3", credentials=credentials, cache_discovery=False)
    return LOCAL.drive


def safe_name(name: str) -> bool:
    return bool(name and name.casefold() not in {".", "..", ".git"} and "/" not in name
                and "\\" not in name and not any(ord(c) < 32 or ord(c) == 127 for c in name))


def listing(folder_id: str) -> list[dict]:
    result = []
    todo = [(folder_id, Path())]
    seen = set()
    while todo:
        parent, relative = todo.pop()
        if parent in seen:
            raise ValueError("Drive folder cycle or repeated folder ID: " + parent)
        seen.add(parent)
        token = None
        children = []
        while True:
            response = service().files().list(
                q="'" + parent.replace("'", "\\'") + "' in parents and trashed = false",
                fields="nextPageToken,files(id,name,mimeType,size,md5Checksum)",
                pageSize=1000, pageToken=token, supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            ).execute(num_retries=5)
            children.extend(response.get("files", []))
            token = response.get("nextPageToken")
            if not token:
                break
        names = collections.Counter(item["name"].casefold() for item in children)
        for item in children:
            name = item["name"]
            if not re.fullmatch(r"[A-Za-z0-9_-]+", item["id"]):
                raise ValueError("Unexpected Drive file ID")
            if not safe_name(name) or names[name.casefold()] != 1:
                # A duplicate folder may conceal arbitrarily many files; abort
                # before downloading rather than silently losing those files.
                raise ValueError(f"Unsafe or conflicting name in {relative}: {name!r}")
            path = relative / name
            if item["mimeType"] == FOLDER:
                todo.append((item["id"], path))
            else:
                result.append({**item, "path": path})
    return sorted(result, key=lambda item: str(item["path"]))


def digest(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_destination(root: Path, relative: Path) -> Path:
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"Symlink in destination: {current}")
    return current


def download(item: dict, root: Path, temp: Path) -> str:
    from googleapiclient.http import MediaIoBaseDownload
    dest = safe_destination(root, item["path"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest = safe_destination(root, item["path"])
    tmp = temp / item["id"]
    try:
        with tmp.open("wb") as output:
            request = service().files().get_media(fileId=item["id"], supportsAllDrives=True)
            transfer = MediaIoBaseDownload(output, request, chunksize=4 * 1024 * 1024)
            complete = False
            while not complete:
                _, complete = transfer.next_chunk(num_retries=5)
        if tmp.stat().st_size != int(item["size"]) or digest(tmp) != item["md5Checksum"]:
            raise ValueError("Downloaded file size or MD5 mismatch")
        # Atomic creation, never overwrite a local file that appeared meanwhile.
        os.link(tmp, dest)
        return "downloaded"
    finally:
        tmp.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder_id", help="Drive ID of the source folder")
    parser.add_argument("destination", type=Path, help="destination folder inside the current Git repository")
    parser.add_argument("--batch-size", type=int, default=150, help="maximum files per commit (default: 150)")
    parser.add_argument("--batch-mib", type=int, default=75, help="target maximum downloaded MiB per batch (default: 75)")
    parser.add_argument("--max-file-mib", type=int, default=95, help="skip files larger than this (default: 95 MiB)")
    parser.add_argument("--workers", type=int, default=8, help="parallel downloads (default: 8)")
    parser.add_argument("--commit", action="store_true", help="commit each batch; requires a clean working tree")
    parser.add_argument("--push", action="store_true", help="also push each commit to origin on the current branch")
    args = parser.parse_args()
    if min(args.batch_size, args.batch_mib, args.max_file_mib, args.workers) < 1:
        parser.error("batch-size, sizes and workers must be positive")
    if args.max_file_mib > 95:
        parser.error("max-file-mib cannot exceed 95: GitHub rejects files >= 100 MiB")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.folder_id):
        parser.error("invalid Drive folder ID")
    repo = Path(git("rev-parse", "--show-toplevel", cwd=Path.cwd(), capture=True)).resolve()
    # Reject symlink destination components, including the final component.
    raw_root = Path(os.path.abspath(args.destination))
    if not raw_root.is_relative_to(repo) or raw_root == repo or ".git" in raw_root.relative_to(repo).parts:
        parser.error("destination must be a non-root directory inside the repository")
    root = safe_destination(repo, raw_root.relative_to(repo))
    branch = git("branch", "--show-current", cwd=repo, capture=True)
    if not branch:
        parser.error("detached HEAD is not supported")
    if args.commit or args.push:
        if git("status", "--porcelain", "--untracked-files=normal", cwd=repo, capture=True):
            parser.error("working tree must be clean before using --commit or --push")
    try:
        items = listing(args.folder_id)  # Complete inventory before writing anything.
    except Exception as exc:
        print(f"Drive enumeration failed; no files downloaded: {exc}", file=sys.stderr)
        return 1
    root.mkdir(parents=True, exist_ok=True)
    pending, matched, skipped = [], 0, []
    for item in items:
        dest = safe_destination(root, item["path"])
        reason = None
        if not item.get("md5Checksum") or item.get("size") is None:
            reason = "unsupported or no binary size/MD5"
        elif int(item["size"]) > args.max_file_mib * 1024 * 1024:
            reason = "file exceeds configured size limit"
        elif dest.exists():
            if dest.is_file() and dest.stat().st_size == int(item["size"]) and digest(dest) == item["md5Checksum"]:
                matched += 1
                continue
            reason = "existing path differs; not overwritten"
        elif (args.commit or args.push) and subprocess.run(
            ["git", "check-ignore", "-q", "--", str(dest.relative_to(repo))], cwd=repo
        ).returncode == 0:
            reason = "destination is ignored by Git"
        if reason:
            skipped.append((str(item["path"]), reason))
        else:
            pending.append(item)
    batches, batch, size = [], [], 0
    for item in pending:
        file_size = int(item["size"])
        if batch and (len(batch) >= args.batch_size or size + file_size > args.batch_mib * 1024 * 1024):
            batches.append(batch)
            batch, size = [], 0
        batch.append(item)
        size += file_size
    if batch:
        batches.append(batch)
    imported = 0
    failures = []
    with tempfile.TemporaryDirectory(prefix=".drive-batch-", dir=root) as temporary:
        for number, batch in enumerate(batches, 1):
            completed = []
            with ThreadPoolExecutor(max_workers=args.workers) as executor:
                futures = {executor.submit(download, item, root, Path(temporary)): item for item in batch}
                for future in as_completed(futures):
                    item = futures[future]
                    try:
                        future.result()
                        completed.append(item)
                    except Exception as exc:
                        failures.append((str(item["path"]), str(exc)))
            imported += len(completed)
            if completed and (args.commit or args.push):
                paths = [str((root / item["path"]).relative_to(repo)) for item in completed]
                git("add", "--", *paths, cwd=repo)
                git("commit", "-m", f"Import Drive batch {number} ({len(paths)} files)", cwd=repo)
                if args.push:
                    git("push", "origin", branch, cwd=repo)
            print(f"Batch {number}/{len(batches)}: {len(completed)}/{len(batch)} imported", flush=True)
    for name, reason in skipped + failures:
        print(f"NOT IMPORTED: {name}: {reason}", file=sys.stderr)
    print(f"Drive files: {len(items)}; already matching: {matched}; imported: {imported}; unresolved: {len(skipped) + len(failures)}")
    return 1 if skipped or failures else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Import stopped: {exc}", file=sys.stderr)
        raise SystemExit(1)

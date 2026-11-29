#!/usr/bin/env python3
"""Audit selected local Minecraft resource references without changing source files.

This is a static, deliberately limited check, not a Minecraft/Forge validator or
Google Drive comparison. Only explicitly namespaced zitraksmode model and texture
references in model and blockstate JSON are checked; aliases and vanilla assets
are left to the game. Results include unused/legacy resources and may be benign.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


def audit(resources: Path) -> dict:
    resources = resources.resolve()
    assets = resources / "assets" / "zitraksmode"
    invalid_json = []
    parsed = {}
    for file in sorted(resources.rglob("*.json")):
        try:
            parsed[file] = json.loads(file.read_text(encoding="utf-8-sig"))
        except (ValueError, UnicodeError, OSError) as error:
            invalid_json.append({"path": file.relative_to(resources).as_posix(), "error": str(error)})

    missing: dict[str, set[str]] = defaultdict(set)
    checked = 0

    def check(kind: str, value: object, source: Path) -> None:
        nonlocal checked
        if not isinstance(value, str) or not value.startswith("zitraksmode:"):
            return
        name = value.split(":", 1)[1]
        # Ignore malformed paths rather than allowing a path outside the assets tree.
        if not name or name.startswith("/") or ".." in Path(name).parts:
            return
        target = assets / kind / (name + (".json" if kind == "models" else ".png"))
        checked += 1
        if not target.is_file():
            missing[target.relative_to(resources).as_posix()].add(source.relative_to(resources).as_posix())

    def blockstate_models(value: object, source: Path) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "model":
                    check("models", item, source)
                else:
                    blockstate_models(item, source)
        elif isinstance(value, list):
            for item in value:
                blockstate_models(item, source)

    for path, data in parsed.items():
        if not isinstance(data, dict):
            continue
        if path.is_relative_to(assets / "models"):
            check("models", data.get("parent"), path)
            textures = data.get("textures", {})
            if isinstance(textures, dict):
                for ref in textures.values():
                    check("textures", ref, path)
            overrides = data.get("overrides", [])
            if isinstance(overrides, list):
                for override in overrides:
                    if isinstance(override, dict):
                        check("models", override.get("model"), path)
        elif path.is_relative_to(assets / "blockstates"):
            blockstate_models(data, path)

    image_formats = defaultdict(int)
    mislabeled = []
    for path in sorted((assets / "textures").rglob("*.png")):
        with path.open("rb") as file:
            header = file.read(16)
        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            kind = "png"
        elif header.startswith(b"\xff\xd8\xff"):
            kind = "jpeg"
        elif header[:4] == b"RIFF" and header[8:12] == b"WEBP":
            kind = "webp"
        else:
            kind = "unknown"
        image_formats[kind] += 1
        if kind != "png":
            mislabeled.append({"path": path.relative_to(resources).as_posix(), "format": kind})

    return {
        "json_files_checked": len(parsed) + len(invalid_json),
        "invalid_json": invalid_json,
        "explicit_local_model_texture_references_checked": checked,
        "missing_resources": [{"path": p, "referenced_by": sorted(s)} for p, s in sorted(missing.items())],
        "png_extension_formats": dict(sorted(image_formats.items())),
        "non_png_files_with_png_extension": mislabeled,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resources", nargs="?", type=Path, default=Path("src/main/resources"))
    parser.add_argument("--output", type=Path, help="write JSON report to this file")
    args = parser.parse_args()
    if not args.resources.is_dir():
        parser.error(f"resource directory does not exist: {args.resources}")
    report = json.dumps(audit(args.resources), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    else:
        print(report, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

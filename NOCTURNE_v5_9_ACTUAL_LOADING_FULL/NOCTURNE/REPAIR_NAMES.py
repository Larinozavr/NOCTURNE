"""Conservatively repair UTF-8 filenames wrongly decoded as CP437 in old ZIP files.
Only renames when the repaired target does not already exist. Never edits contents.
"""
from __future__ import annotations
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent

def decode_mojibake(name: str) -> str | None:
    if '╨' not in name and '╤' not in name:
        return None
    try:
        correct = name.encode('cp437').decode('utf-8')
    except (UnicodeError, ValueError):
        return None
    return correct if correct != name and ('/' not in correct and '\\' not in correct) else None

def main() -> None:
    print('NOCTURNE - safe filename repair (does not modify file contents)')
    changed = 0
    skipped = 0
    # Only the app directory root and the scheme folder are supported.
    # Do not touch saved data in other folders, venv or backup copies.
    for parent in (ROOT, ROOT / 'Схемы'):
        if not parent.is_dir():
            continue
        for source in list(parent.iterdir()):
            replacement = decode_mojibake(source.name)
            if replacement is None:
                continue
            target = source.with_name(replacement)
            if target.exists():
                print('SKIP (exists):', source.name, '->', target.name)
                skipped += 1
            else:
                source.rename(target)
                print('RENAMED:', source.name, '->', target.name)
                changed += 1
    print(f'Renamed: {changed}; skipped: {skipped}')
    print('Existing workbook values, source files and backups were not changed.')

if __name__ == '__main__':
    main()

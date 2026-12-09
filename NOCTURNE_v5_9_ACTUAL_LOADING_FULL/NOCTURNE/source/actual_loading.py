"""Operator-confirmed current bunker contents, independent of catalog and plans.

One bunker holds either one concrete part, is confirmed empty, or has not yet
been checked this shift.  Nothing in this module writes to NOCTURNE's catalog.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile

from catalog_store import CODES

FORMAT_VERSION = 1


class ActualLoadingError(ValueError):
    pass


def timestamp():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds')


def default_file():
    if os.name == 'nt':
        root = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')
    else:
        root = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share')
    return root / 'NOCTURNE' / 'actual_loading.json'


def blank():
    now = timestamp()
    return {'format': FORMAT_VERSION, 'started_at': now, 'updated_at': now,
            'bunkers': {code: {'part': None, 'confirmed': False, 'checked_at': None}
                        for code in CODES}}


def validate(state):
    if not isinstance(state, dict) or state.get('format') != FORMAT_VERSION:
        raise ActualLoadingError('Неизвестный формат локальной базы фактической загрузки')
    bunkers = state.get('bunkers')
    if not isinstance(bunkers, dict) or set(bunkers) != set(CODES):
        raise ActualLoadingError('В базе фактической загрузки должны присутствовать ровно 34 бункера')
    for code, item in bunkers.items():
        if not isinstance(item, dict):
            raise ActualLoadingError(f'{code}: испорченная запись загрузки')
        part = item.get('part')
        confirmed = item.get('confirmed')
        if part is not None and (not isinstance(part, str) or not part.strip()):
            raise ActualLoadingError(f'{code}: некорректное название детали')
        if type(confirmed) is not bool:
            raise ActualLoadingError(f'{code}: некорректное подтверждение')
        if confirmed and not item.get('checked_at'):
            raise ActualLoadingError(f'{code}: нет времени подтверждения')
    return state


def load(path=None):
    path = Path(path) if path is not None else default_file()
    if not path.exists():
        return blank()
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (UnicodeError, json.JSONDecodeError, OSError) as exc:
        raise ActualLoadingError(f'Невозможно прочитать {path}: {exc}') from exc
    return validate(data)


def save(state, path=None):
    """Atomic JSON write with one recovery copy of the prior valid contents."""
    validate(state)
    path = Path(path) if path is not None else default_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmpname = tempfile.mkstemp(prefix='.actual_loading_', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as out:
            json.dump(state, out, ensure_ascii=False, indent=2)
            out.write('\n')
            out.flush()
            os.fsync(out.fileno())
        if path.is_file():
            backup = path.with_suffix('.json.bak')
            shutil.copy2(path, backup)
        os.replace(tmpname, path)
    finally:
        if os.path.exists(tmpname):
            os.unlink(tmpname)
    return path


def change(state, code, part=None, confirmed=False):
    """Update one bunker. `part=None, confirmed=True` means VERIFIED EMPTY."""
    validate(state)
    if code not in state['bunkers']:
        raise ActualLoadingError(f'Неизвестный бункер: {code}')
    part = part.strip() if isinstance(part, str) else None
    if part == '':
        part = None
    entry = state['bunkers'][code]
    entry['part'] = part
    entry['confirmed'] = bool(confirmed)
    entry['checked_at'] = timestamp() if confirmed else None
    state['updated_at'] = timestamp()
    return state


def start_shift(state):
    """Keep the last-known material but require every bunker to be checked again."""
    validate(state)
    state['started_at'] = timestamp()
    state['updated_at'] = state['started_at']
    for entry in state['bunkers'].values():
        entry['confirmed'] = False
        entry['checked_at'] = None
    return state


def counts(state):
    validate(state)
    verified = sum(int(item['confirmed']) for item in state['bunkers'].values())
    loaded = sum(bool(item['confirmed'] and item['part']) for item in state['bunkers'].values())
    empty = verified - loaded
    return {'verified': verified, 'total': len(CODES), 'loaded': loaded,
            'empty': empty, 'unchecked': len(CODES) - verified}


def initial_state(state):
    """Return reliable loaded parts, or block optimization on incomplete facts."""
    summary = counts(state)
    if summary['unchecked']:
        missing = [code for code in CODES if not state['bunkers'][code]['confirmed']]
        raise ActualLoadingError(
            f'Проверено {summary["verified"]}/{summary["total"]} бункеров. '
            f'Не проверены: {", ".join(missing)}')
    return {code: item['part'] for code, item in state['bunkers'].items()
            if item['part'] is not None}

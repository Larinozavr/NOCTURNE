"""Validated, pure, transactional operations on the editable catalog draft."""
from __future__ import annotations
from copy import deepcopy
from catalog_store import CODES, CatalogError
from engine import normalize


def copy_or_move_part(catalog, name, source, target, move=False):
    """Return a validated new draft without mutating the caller's catalog.

    Copy adds another valid bunker assignment; move adds it then removes the
    old assignment. Existing matches in *other* bunkers remain untouched.
    """
    if source not in CODES or target not in CODES:
        raise CatalogError('Неизвестный физический бункер')
    if source == target:
        return catalog, False
    key=normalize(name)
    if not key:
        raise CatalogError('Пустое название детали')
    src=catalog.bunkers[source]
    matching=[s for s in src.parts if normalize(s)==key]
    if not matching:
        raise CatalogError(f'{source}: деталь отсутствует в исходном бункере')
    draft=deepcopy(catalog)
    dest=draft.bunkers[target]
    already=any(normalize(s)==key for s in dest.parts)
    if already and not move:
        return catalog, False
    if not already:
        dest.parts.append(matching[0])
    if move:
        draft.bunkers[source].parts=[s for s in draft.bunkers[source].parts if normalize(s)!=key]
    draft.validate()
    return draft, True

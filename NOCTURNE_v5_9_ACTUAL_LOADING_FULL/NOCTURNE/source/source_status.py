"""Pure, deterministic per-PDF diagnostics for NOCTURNE GUI.

Machine-assembly packages are the only relevant packages. Source paths are
retained exactly as emitted by the parser so ZIP-folder input remains visible.
"""
from collections import defaultdict


def describe_sources(packages, issues):
    """Returns rows with file, status, affected packages and issue details."""
    result = {}
    for p in packages:
        source = str(p['source'])
        row = result.setdefault(source, {'source': source, 'model': [], 'packages': [],
                                         'issues': [], 'unknown': 0, 'conflicts': 0, 'status': 'ok'})
        row['packages'].append(p)
        if p['model'] not in row['model']:
            row['model'].append(p['model'])

    # A single issue can affect multiple packages, including packages from
    # different files. Count each source's unique (part, reason, package) once.
    seen = defaultdict(set)
    for rec in issues:
        for occ in rec.get('packages', []):
            source = str(occ['source'])
            if source not in result:
                continue
            stamp = (str(rec['part']), str(rec['reason']), str(occ['model']), str(occ['package']))
            if stamp in seen[source]:
                continue
            seen[source].add(stamp)
            row = result[source]
            row['issues'].append({'part': rec['part'], 'reason': rec['reason'],
                                  'package': occ['package'], 'model': occ['model'],
                                  'qty': occ['qty'], 'description': rec.get('description','')})
            if rec['reason'] == 'Конфликт':
                row['conflicts'] += 1
            else:
                row['unknown'] += 1

    for row in result.values():
        row['status'] = 'conflict' if row['conflicts'] else ('unknown' if row['unknown'] else 'ok')
        row['issues'].sort(key=lambda x: (str(x['package']), x['reason'], x['part']))
    return sorted(result.values(), key=lambda r: ({'conflict': 0, 'unknown': 1, 'ok': 2}[r['status']],r['source'].casefold()))


def package_problem_index(packages, issues):
    """Return (source, model, package) -> (conflicts, unknown) for each package."""
    out = {(p['source'], p['model'], p['package']): [0,0] for p in packages}
    visited = set()
    for issue in issues:
        for occ in issue.get('packages', []):
            key = (occ['source'], occ['model'], occ['package'])
            dedup = (key, issue['part'], issue['reason'])
            if key not in out or dedup in visited:
                continue
            visited.add(dedup)
            out[key][0 if issue['reason'] == 'Конфликт' else 1] += 1
    return out

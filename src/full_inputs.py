"""Verify complete-input resolver observations, including collapsed states."""
from hashlib import sha256
import json

from .archive import DEBIAN


def fingerprint(plan):
    """SHA-256 of UTF-8 JSON. Name-sorted keys and a space after each separator."""
    raw = json.dumps(plan, sort_keys=True, ensure_ascii=True, separators=(', ', ': '))
    return sha256(raw.encode('utf-8')).hexdigest()


def configurations(series, db, digests):
    """Map full security, updates and base hashes to the projected solver key."""
    inputs = {}
    for i, sec in enumerate(db['security']['days']):
        base = db['base']['days'][i if series in DEBIAN else 0]
        updates = db['updates']['days'][i] if 'updates' in db else None
        if updates is not None:
            assert sec[0] == updates[0]
        if series in DEBIAN:
            assert sec[0] == base[0]
        key = series + '-' + sec[5] + '-' + (
            base[5] if series in DEBIAN else updates[5] if updates else '_')
        raw = (digests[sec[3]], digests[updates[3]] if updates else '_', digests[base[3]])
        if inputs.setdefault(raw, key) != key:
            raise ValueError('The same full index combination has incompatible projections')
    return inputs


def compare(series, scope, db, projected, observations, previous):
    """Require a complete, one-to-one set of records for each distinct full input."""
    available = configurations(series, db, observations['indexes'])
    if scope in ('aligned', 'timing'):
        existing = previous['both' if scope == 'aligned' else 'security']
        available = {r: k for r, k in available.items() if r not in existing}
    elif scope in ('security', 'both'):
        previous[scope] = set(available)
    if set(available.values()) != set(projected):
        raise ValueError('Uncovered input in ' + series + ' ' + scope)
    seen = set()
    total = 0
    for sec, upd, base, hashes in observations['plans'][series + '.' + scope]:
        key = (sec, upd, base)
        if key in seen or key not in available:
            raise ValueError('Repeated or unknown full input')
        seen.add(key)
        chosen = projected[available[key]]
        if set(chosen) != set(hashes):
            raise ValueError('Unmatched image profile')
        for name, plan in chosen.items():
            if fingerprint(plan) != hashes[name]:
                raise ValueError('Unabridged APT result differs for ' + available[key] + ' ' + name)
            total += 1
    if seen != set(available):
        raise ValueError('Missing unabridged APT result')
    return dict(full_states=len(seen), full_simulations=total, full_matches=total)

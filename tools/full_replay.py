"""Run APT on verified original status databases and full package indexes.

Point --local to a local archive containing lists/<Packages.xz SHA-256>.xz.
Supply original /var/lib/dpkg/status files as <series>-<profile>.status
under --status-dir. Use a separate directory for refreshed images.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import lzma
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.archive import DEBIAN, UBUNTU, read, source
from src.full_inputs import compare, fingerprint
from tools.apt_replay import prepare, parse


def checked_status(series, scope, directory):
    profiles = read('debian-profiles' if series in DEBIAN else
                    'refresh-profiles' if scope == 'refresh' else 'profiles')
    output = {}
    for profile in (('genericcloud',) if series in DEBIAN else ('minimal', 'server')):
        name = series + '-' + profile
        raw = (directory / (name + '.status')).read_bytes()
        if sha256(raw).hexdigest() != profiles[name]['status_sha256']:
            raise ValueError('Status digest differs for ' + name)
        output[name] = {'status': raw.decode('utf-8')}
    return output


def write_index(folder, local, index, lookup):
    """Accept any of the exact compressed representations of this index."""
    if not re.fullmatch(r'[0-9a-f]{64}', index):
        raise ValueError('Invalid Packages digest')
    for key in lookup[index]:
        if not re.fullmatch(r'[0-9a-f]{64}', key):
            raise ValueError('Invalid Packages.xz digest')
        path = local / 'lists' / (key + '.xz')
        if not path.is_file():
            continue
        packed = path.read_bytes()
        if sha256(packed).hexdigest() != key:
            raise ValueError('Compressed index digest differs for ' + key)
        raw = lzma.decompress(packed)
        if sha256(raw).hexdigest() != index:
            raise ValueError('Full index digest differs for ' + index)
        (folder / (index + '.Packages')).write_bytes(raw)
        return
    raise FileNotFoundError('Missing local index. Expected one of ' + ', '.join(lookup[index]))


def native(folder):
    return subprocess.check_output(['bash', 'run'], cwd=folder, text=True)


def checks(series, scope, observations):
    """Order the observations by first occurrence in the archive."""
    previous = {}
    linked = {'aligned': 'both', 'timing': 'security'}
    for name in ([linked[scope], scope] if scope in linked else [scope]):
        db = source(series, name)
        compare(series, name, db, read('apt.' + series + '.' + name), observations, previous)
    from src.full_inputs import configurations
    mapping = configurations(series, db, observations['indexes'])
    rows = {(s, u, b): hashes for s, u, b, hashes in observations['plans'][series + '.' + scope]}
    return [(hashes, rows[hashes]) for hashes in mapping if hashes in rows]


def replay(series, scope, local, status_dir, observations, start=0, sample=0, execute=native):
    rows = checks(series, scope, observations)
    if start < 0 or sample < 0 or start >= len(rows):
        raise ValueError('Select a valid case offset and a nonnegative sample size')
    profiles = checked_status(series, scope, status_dir)
    lookup = {}
    for compressed, raw in observations['indexes'].items():
        lookup.setdefault(raw, []).append(compressed)
    done = 0
    for j, (hashes, expected) in enumerate(rows[start:start + sample if sample else None], start):
        case = series + '-full-' + str(j)
        with tempfile.TemporaryDirectory() as temp:
            job = Path(temp) / 'job'
            prepare(job, series, scope, profiles, {}, {case: hashes})
            (job / 'unabridged').touch()
            for key in set(hashes) - {'_'}:
                write_index(job / series, local, key, lookup)
            text = execute(job)
            if 'VERSION apt 2.8.3 (' not in text:
                raise RuntimeError('Expected APT 2.8.3')
            plans = parse(text)
            if set(plans) != {case} or {name: fingerprint(plan) for name, plan in plans[case].items()} != expected:
                raise RuntimeError('Full-input mismatch for ' + case)
            done += len(expected)
        print(case, len(expected), 'plans matched', flush=True)
    return done


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--series', required=True, choices=UBUNTU + DEBIAN)
    cli.add_argument('--scope', default='security',
                     choices=('security', 'both', 'timing', 'aligned', 'add', 'addboth', 'refresh'))
    cli.add_argument('--local', required=True, type=Path)
    cli.add_argument('--status-dir', required=True, type=Path)
    cli.add_argument('--start', type=int, default=0, help='zero-based full input number')
    cli.add_argument('--sample', type=int, default=0, help='number of inputs, zero for all remaining')
    args = cli.parse_args()
    if args.series in DEBIAN and args.scope != 'security':
        cli.error('Use the security scope for Debian')
    count = replay(args.series, args.scope, args.local, args.status_dir, read('unabridged'),
                   args.start, args.sample)
    print(args.series, args.scope, count, 'full-input comparisons passed')


if __name__ == '__main__':
    main()

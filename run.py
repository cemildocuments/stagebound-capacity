#!/usr/bin/env python3
"""Recompute integer results from the frozen archive, plan and notice records."""
from __future__ import annotations
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import csv
import os
import sys
from src.analysis import one_series
from src.audit import pooled
from src.extension import schedule as extension
from src.decision_tree import validate as validate_tree
from src.exhaustive import check,calendars,charged,named
from src.variants import spot_checks
from src.panel import ROOT, UBUNTU, DEBIAN

def digest(file):
    return sha256(file.read_bytes()).hexdigest()

def write(base,key,values):
    if not values:
        raise ValueError('empty '+key)
    path=base/(key+'.csv')
    with path.open('w',encoding='utf-8',newline='') as f:
        output=csv.DictWriter(f,list(values[0]),lineterminator='\n')
        output.writeheader()
        for row in values:
            assert row.keys()==values[0].keys(),(key,row)
            output.writerow(row)
    print(f'{path.name:25} {len(values):7} rows   {digest(path)[:12]}',flush=True)
    return path

def validate(files,manifest):
    expected={name:val for val,name in (line.split() for line in manifest.read_text().splitlines())}
    assert set(expected)=={f.name for f in files},manifest
    for file in files:
        if digest(file)!=expected[file.name]:
            raise ValueError(f'hash mismatch: {file.name}')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=min(os.cpu_count() or 1,5))
    parser.add_argument('--output',type=Path,default=ROOT/'results')
    parser.add_argument('--verify',action='store_true',help='verify input and output checksums')
    args=parser.parse_args()
    if args.workers<1:
        parser.error('--workers must be positive')
    if not __debug__:
        raise SystemExit('Run without Python optimization flags to keep all checks active.')
    args.output.mkdir(parents=True,exist_ok=True)
    if args.verify:
        validate(list((ROOT/'data').glob('*.xz')),ROOT/'data'/'SHA256SUMS')
        print('Verified all input files.',flush=True)
    rows=defaultdict(list)
    with ProcessPoolExecutor(max_workers=args.workers) as workers:
        tasks=[(s,('security','both')) for s in UBUNTU]+[(s,('security',)) for s in DEBIAN]
        batch=[workers.submit(one_series,job) for job in tasks]
        grid=[workers.submit(check,(9,h)) for h in range(1,7)]
        extra=[workers.submit(calendars,(7,h)) for h in range(1,7)]
        exposure=[workers.submit(charged,(6,h,p)) for h in range(1,7) for p in range(1,6)]
        veto=[workers.submit(named,(6,h)) for h in range(1,5)]
        trees=[workers.submit(validate_tree,(9,h,g)) for h in range(1,7) for g in range(1,h+1)]
        for job,res in zip(tasks,batch):
            for k,values in res.result().items():
                rows[k].extend(values)
            print('Replayed',job[0],flush=True)
        extension(workers,rows)
        rows['exhaustive']=[future.result() for future in grid]
        rows['calendars']=[future.result() for future in extra]
        rows['charged']=[future.result() for future in exposure]
        rows['named']=[future.result() for future in veto]
        rows['decision_tree']=[future.result() for future in trees]
        for definition in rows['exhaustive']:
            fixed=[r for r in rows['decision_tree'] if r['h']==definition['h']]
            assert sum(r['histories'] for r in fixed)==definition['lead_cases']
            assert sum(r['alerts'] for r in fixed)==definition['standby_alerts']
    rows['controls']=list(spot_checks())
    rows['totals']=list(pooled(rows))
    paths=[write(args.output,k,rows[k]) for k in sorted(rows)]
    if args.verify:
        validate(paths,ROOT/'expected.sha256')
        print('All results agree byte for byte.')
if __name__=='__main__':
    main()

"""Regenerate and compare the frozen APT plans on a compatible Linux machine.

This uses apt-get --simulate, an isolated configuration, synthetic origin
labels and a private state directory. No repository or system update is made.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import lzma
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(ROOT))
from src.archive import DEBIAN, UBUNTU, read, records, key

SERIES=UBUNTU+DEBIAN

def prepare(folder,series,scope,profiles,pockets,cases):
    """Construct input to one offline job, preserving the source stanza order."""
    folder.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(ROOT/'tools'/'apt_run.sh',folder/'run')
    if scope in ('add','addboth'):
        (folder/'allow-new').touch()
    scope='both' if scope in ('both','aligned','addboth') else 'security'
    sub=folder/series
    sub.mkdir(exist_ok=True)
    (sub/'group').write_text(f'{series} {scope}\n')
    for k in (('genericcloud',) if series in DEBIAN else ('minimal','server')):
        (sub/k).write_text(profiles[f'{series}-{k}']['status'])
    for name,col in [('security',0),('updates',1),('base',2)]:
        if name not in pockets:
            continue
        p=pockets[name]
        table=p['cards']
        assert not any('\x1e' in row for row in table)
        (sub/(name+'.cards')).write_text(''.join(row.replace('\n','\x1e')+'\n' for row in table))
        for h in sorted({v[col] for v in cases.values()}):
            (sub/(h+'.ids')).write_text(' '.join(str(n+1) for n in p['states'][h])+'\n')
    (sub/'cases').write_text(''.join(f'{k} {s} {u} {b}\n' for k,(s,u,b) in sorted(cases.items())))

def parse(text):
    out={}
    case=None
    complete=False
    expand=False
    for line in text.splitlines():
        if line=='EXPANDED':
            expand=True
        elif line.startswith('BEGIN '):
            assert case is None
            _,k,name=line.split()
            case=(k,name)
            upgrades={}
            n=None
            new=0
        elif line.startswith('COUNTS '):
            fields=line.split()
            assert len(fields)==5 and fields[3]=='0' and (expand or fields[2]=='0'),line
            n=int(fields[1])+int(fields[2])
            expected=int(fields[2])
        elif line.startswith('DONE '):
            assert tuple(line.split()[1:])==case and len(upgrades)==n and new==expected,(line,len(upgrades),n)
            k,name=case
            assert name not in out.get(k,{})
            out.setdefault(k,{})[name]=upgrades
            case=None
        elif case is not None and '=' in line:
            if line.startswith('NEW '):
                assert expand
                new+=1
                line=line[4:]
            p,v=line.strip().split('=',1)
            p=p.removesuffix(':amd64')
            assert re.fullmatch(r'[a-z0-9+.-]+',p) and p not in upgrades,(p,v)
            upgrades[p]=v
        elif case is not None:
            raise ValueError('Unexpected APT output '+repr(line))
        elif line=='COMPLETE':
            complete=True
    assert not case and complete and out
    assert all(set(row)==({'genericcloud'} if k.split('-')[0] in DEBIAN else {'minimal','server'}) for k,row in out.items())
    return out

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=2)
    parser.add_argument('--sample',type=int,default=0,help='first N distinct input states per series and scope')
    args=parser.parse_args()
    if not shutil.which('apt-get'):
        raise SystemExit('Native check uses Linux with APT 2.8.3. The offline analysis uses the included plans.')
    print(subprocess.check_output(['apt-get','--version'],text=True).splitlines()[0])
    profiles=read('profiles')
    profiles.update(read('debian-profiles'))
    for series in SERIES:
        for scope in (('security',) if series in DEBIAN else ('security','both','timing','aligned','refresh','add','addboth')):
            pockets,cases=records(series,scope)
            active=read('refresh-profiles') if scope=='refresh' else profiles
            expected=read('apt.'+series+'.'+scope)
            assert cases.keys()==expected.keys()
            if args.sample:
                cases=dict(list(cases.items())[:args.sample])
            def run(part):
                with tempfile.TemporaryDirectory() as name:
                    loc=Path(name)
                    prepare(loc,series,scope,active,pockets,part)
                    txt=subprocess.check_output(['bash','run'],cwd=loc,text=True)
                    plans=parse(txt)
                    assert set(plans)==set(part)
                    for k in plans:
                        if plans[k]!=expected[k]:
                            raise RuntimeError('APT plan differs for '+k)
            items=list(cases.items())
            parts=[dict(items[i::args.workers]) for i in range(min(args.workers,len(items)))]
            with ThreadPoolExecutor(args.workers) as pool:
                list(pool.map(run,parts))
            print(series,scope,(1 if series in DEBIAN else 2)*len(cases),'plans matched',flush=True)
if __name__=='__main__':
    main()

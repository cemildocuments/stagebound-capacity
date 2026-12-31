"""Assemble the original, alternate-clock, and refreshed-template input frames."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
import json
import lzma

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
DEBIAN=('bookworm','trixie')
UBUNTU=('focal','jammy','noble')
REFRESH={'focal':'20241001','jammy':'20260601','noble':'20260601'}

def read(label):
    with lzma.open(DATA/(label+'.json.xz'),'rt',encoding='utf-8') as f:
        return json.load(f)

def key(series,sec,other):
    return series+'-'+sec+'-'+other

def source(series,scope,load=read):
    """Each row gives nominal time, signed date, metadata digest, index
    digest, compressed index size, and projected solver state key.
    """
    scope={'add':'security','addboth':'both'}.get(scope,scope)
    assert scope in ('security','both','early','noon','twice','timing','aligned','refresh','old')
    assert series in UBUNTU or (series in DEBIAN and scope=='security')
    pockets={p:load(series+'.'+p) for p in ['base','security']+
             (['updates'] if scope in ('both','aligned') else [])}
    if scope in ('refresh','old'):
        s=pockets['security']
        s['days']=[r for r in s['days'] if r[0]>=REFRESH[series]]
        assert s['days'][0][0]==REFRESH[series]
    if scope in ('early','noon','twice','timing','aligned'):
        for p in ['security']+(['updates'] if scope=='aligned' else []):
            db=pockets[p]
            patch=load(series+'.'+p+'.phase')
            assert len(db['cards'])==patch['old']
            assert not db['states'].keys() & patch['states'].keys()
            db['cards'].extend(patch['cards'])
            db['states'].update(patch['states'])
            prior={}
            noon={}
            for row in patch['days']:
                day,stamp=row[0],row[6]
                assert stamp in ('00','12')
                assert datetime.fromisoformat(row[1])<=datetime.fromisoformat(day+'T'+stamp+':00:00+00:00')
                arr=prior if stamp=='00' else noon
                assert day not in arr
                arr[day]=row[:6]
            merged=[]
            for row in db['days']:
                day=row[0]
                r=prior.get(day,row)
                assert datetime.fromisoformat(r[1])<=datetime.fromisoformat(day+'T00:00:00+00:00')
                if scope in ('early','aligned'):
                    merged.append(r)
                elif scope=='noon':
                    merged.append(noon[day])
                elif scope=='twice':
                    merged.extend([[day+'T'+hm]+raw[1:] for hm,raw in [('000000',r),('120000',noon[day])]])
                elif scope=='timing':
                    if day in prior:
                        merged.append(r)
                    merged.append(noon[day])
            db['days']=merged
    return pockets

def cases(series,pockets):
    sec=pockets['security']
    extra=pockets.get('updates')
    base=pockets['base']
    for p in ([extra] if extra else [])+([base] if series in DEBIAN else []):
        assert [a[0] for a in sec['days']]==[a[0] for a in p['days']]
    result={}
    for i,day in enumerate(sec['days']):
        s=day[-1]
        u=extra['days'][i][-1] if extra else '_'
        b=base['days'][i if series in DEBIAN else 0][-1]
        result[key(series,s,b if series in DEBIAN else u)]=(s,u,b)
    return result

def records(series,scope,load=read):
    """Only genuinely new input combinations require additional solver calls."""
    db=source(series,scope,load)
    inputs=cases(series,db)
    if scope in ('timing','aligned'):
        ordinary=cases(series,source(series,'both' if scope=='aligned' else 'security',load))
        inputs={k:v for k,v in inputs.items() if k not in ordinary}
    return db,inputs

def plans(series,scope,db,load=read):
    scopes={'twice':['security','timing'],'early':['security','timing'],
            'noon':['security','timing'],'old':['security'],'aligned':['both','aligned']}
    table={}
    for name in scopes.get(scope,[scope]):
        part=load(f'apt.{series}.{name}')
        assert table.keys().isdisjoint(part)
        table.update(part)
    return {k:table[k] for k in cases(series,db)}

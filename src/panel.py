"""Transform frozen package and solver facts into dated plan transitions."""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass
from datetime import date,datetime
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
import lzma
import re
from debian.debian_support import NativeVersion

from .archive import ROOT, DATA, DEBIAN, UBUNTU, read, source, plans

@lru_cache(None)
def version(v):
    return NativeVersion(v)

@lru_cache(None)
def higher(u,v):
    return version(u)>version(v)

def identity(card):
    """Fields necessary to join package, source, advisory, and artifact."""
    d=dict(row.split(': ',1) for row in card.splitlines() if ': ' in row)
    assert d['Architecture'] in ('amd64','all')
    n=d['Package']
    v=d['Version']
    src=d.get('Source',n).split()
    return n,v,src[0],src[1].strip('()') if len(src)>1 else v,d['SHA256']

def project(suite,names,ledger):
    """Keep available versions for the inventories, separately for every state."""
    cards=[]
    for card in suite['cards']:
        n=card.split('\n',1)[0][9:]
        if n not in names:
            cards.append(None)
            continue
        label,v,src,sv,digest=identity(card)
        assert label==n
        assert len(digest)==64
        prev=ledger.setdefault((n,v),(src,sv,digest))
        if prev!=(src,sv,digest):
            raise RuntimeError('Ambiguous artifact '+repr((n,v,prev,(src,sv,digest))))
        cards.append((n,v))
    pool={}
    for h,indices in suite['states'].items():
        assert sha256(' '.join(map(str,indices)).encode()).hexdigest()[:32]==h
        pool[h]=frozenset(cards[i] for i in indices if cards[i] is not None)
    hashes=[a[-1] for a in suite['days']]
    return pool,hashes

def published(series):
    """Join exact Ubuntu binary names and versions, or Debian source versions."""
    hits=defaultdict(list)
    if series in DEBIAN:
        data=read('dsa')
        for uid,details in data.items():
            day,s,source,v,cves=details
            if s==series:
                hits[(source,v)].append((uid,day,bool(cves),True,''))
    else:
        data=read('notices')
        for uid,(day,cves,rows) in data['notices'].items():
            if not uid.endswith('-'+series):
                continue
            since=min((data['kev'][c] for c in cves if c in data['kev']),default='')
            for n,v,source,listed in rows:
                hits[(n,v)].append(('USN-'+uid.rsplit('-',1)[0],day,bool(cves),bool(listed),since))
    return hits

def notice_flags(evidence, day):
    """Apply compound criteria to one notice at a time, even for grouped requests."""
    observed = str(day)[:10]
    return dict(linked=bool(evidence),
                cve=any(m[2] for m in evidence),
                listed=any(m[3] for m in evidence),
                prior=any(m[1] < observed and m[2] for m in evidence),
                kev=any(bool(m[4]) for m in evidence),
                kev_prior=any(bool(m[4]) and max(m[1],m[4]) < observed for m in evidence),
                listed_cve=any(m[2] and m[3] for m in evidence),
                listed_prior=any(m[2] and m[3] and m[1] < observed for m in evidence))


def advance(before,after):
    return {p:(before[p],v) for p,v in after.items() if before[p]!=v}

def highest(installed,available):
    out=installed.copy()
    for n,v in available:
        if n in out and higher(v,out[n]):
            out[n]=v
    return out

@dataclass
class Trace:
    series: str
    profile: str
    engine: str
    scope: str
    days: list
    changes: dict
    stamps: list
    info: dict
    transitions: list

    @property
    def size(self):
        return len(self.days)

    @property
    def tags(self):
        return dict(series=self.series,profile=self.profile,engine=self.engine,scope=self.scope)

    @property
    def arrivals(self):
        return {i:set(row['trigger']) for i,row in self.changes.items() if row['trigger']}

    def impact(self,s,h):
        return set().union(*(self.changes[t]['delta'].keys() for t in range(s+1,s+h+1)
                             if t in self.changes))

def build(series,scope,candidate_only=False):
    """One series/scope per worker. Distinct states are reused only within a series."""
    deb=series in DEBIAN
    assert not (deb and scope!='security')
    ps=read('debian-profiles' if deb else ('refresh-profiles' if scope=='refresh' else 'profiles'))
    profiles={k.split('-')[1]:v['installed'] for k,v in ps.items() if k.startswith(series+'-')}
    names=set().union(*profiles.values())
    ledger={}
    pools={}
    sources={}
    db=source(series,scope)
    apt={} if candidate_only else plans(series,scope,db)
    for p,obj in db.items():
        sources[p]=obj['days']
        pools[p]=project(obj,names,ledger)
    del db,obj
    cls=datetime if scope=='twice' else date
    days=[cls.fromisoformat(row[0]) for row in sources['security']]
    step=43200 if scope=='twice' else 86400
    assert all((b-a).total_seconds()==step for a,b in zip(days,days[1:]))
    for rows in sources.values():
        if len(rows)>1:
            assert [d[0] for d in rows]==[d[0] for d in sources['security']]
    hits=published(series)
    archive={}
    used=set()
    for p,rows in sources.items():
        archive[p]=(len(rows),len({row[3] for row in rows}),len(pools[p][0]))
    traces={}
    old={}
    for profile,installed in profiles.items():
        for engine in (['candidate'] if candidate_only or profile=='desktop' else ['apt','candidate']):
            stats=dict(installed=len(installed),active_names=0,states=0,plan_days=0,
                       changes=0,advances=0,drops=0,trigger_days=0,trigger_pairs=0,linked_days=0,
                       cve_days=0,listed_days=0,prior_days=0,kev_days=0,kev_prior_days=0,
                       listed_cve_days=0,listed_prior_days=0,
                       diff_days=0,absent_pairs=0,lower_pairs=0,diff_transitions=0)
            traces[(profile,engine)]=Trace(series,profile,engine,scope,days,{},[],stats,[])
    last_key=None
    for i,day in enumerate(days):
        bh=pools['base'][1][i if deb else 0]
        sh=pools['security'][1][i]
        uh=pools['updates'][1][i] if 'updates' in pools else '_'
        k=series+'-'+sh+'-'+(bh if deb else uh)
        used.add(k)
        if k==last_key:
            for key,tr in traces.items():
                tr.stamps.append(tr.stamps[-1])
                tr.info['plan_days']+=len(old[key][1])
                tr.info['diff_days']+=int(bool(old[key][2]))
                tr.info['absent_pairs']+=old[key][3]
                tr.info['lower_pairs']+=old[key][4]
            continue
        last_key=k
        security=pools['security'][0][sh]
        available=security|pools['base'][0][bh]
        if uh!='_':
            available=available|pools['updates'][0][uh]
        for profile,installed in profiles.items():
            ref=highest(installed,available)
            for engine in (['candidate'] if candidate_only or profile=='desktop' else ['apt','candidate']):
                key=(profile,engine)
                tr=traces[key]
                stats=tr.info
                if engine=='candidate':
                    plan=ref
                else:
                    simulated=apt[k][profile]
                    assert all(p in installed and higher(v,installed[p]) and (p,v) in available
                               for p,v in simulated.items()),(series,i,profile,simulated)
                    plan=installed|simulated
                proposed={n:v for n,v in plan.items() if v!=installed[n]}
                diff={n for n in ref if plan[n]!=ref[n]}
                assert all(higher(ref[n],plan[n]) for n in diff)
                absent=sum(plan[n]==installed[n] for n in diff)
                lower=len(diff)-absent
                stats['plan_days']+=len(proposed)
                stats['diff_days']+=int(bool(diff))
                stats['absent_pairs']+=absent
                stats['lower_pairs']+=lower
                if i and proposed==old[key][1]:
                    tr.stamps.append(tr.stamps[-1])
                else:
                    # Each (name,version) maps to one verified archive digest. Baseline
                    # files are fixed within a profile throughout all replays.
                    content=''.join(n+'='+v+' '+ledger[(n,v)][2]+'\n' for n,v in sorted(proposed.items()))
                    tr.stamps.append(sha256(content.encode()).hexdigest())
                if i and tr.stamps[-1]!=tr.stamps[-2]:
                    prev=old[key][0]
                    delta=advance(prev,plan)
                    assert delta
                    triggers=set()
                    evidence=set()
                    for n,(u,v) in sorted(delta.items()):
                        up=higher(v,u)
                        stats['advances' if up else 'drops']+=1
                        is_trigger=up and (n,v) in security
                        meta=ledger.get((n,v),(n,v,'baseline'))
                        matched=[]
                        if is_trigger:
                            triggers.add(n)
                            matched=hits[(meta[0],meta[1]) if deb else (n,v)]
                            evidence.update(matched)
                        tr.transitions.append(dict(**tr.tags,date=str(day),binary=n,old=u,new=v,
                            source=meta[0],source_version=meta[1],sha256=meta[2],increase=int(up),
                            security=int(is_trigger),prior_available=int((n,u) in available or u==installed[n]),
                            notices='|'.join(sorted({m[0] for m in matched}))))
                    flags=notice_flags(evidence, day)
                    stats['changes']+=1
                    stats['trigger_days']+=int(bool(triggers))
                    stats['trigger_pairs']+=len(triggers)
                    for f,x in flags.items():
                        stats[f+'_days']+=int(x)
                    tr.changes[i]=dict(delta=delta,trigger=sorted(triggers),**flags)
                old[key]=(plan,proposed,diff,absent,lower)
    assert candidate_only or used==set(apt)
    for (profile,engine),tr in traces.items():
        tr.info['states']=len(set(tr.stamps))
        tr.info['active_names']=len({row['binary'] for row in tr.transitions})
        other=traces[(profile,'candidate')]
        tr.info['diff_transitions']=len(set(other.changes)^set(tr.changes))
    return list(traces.values()),archive

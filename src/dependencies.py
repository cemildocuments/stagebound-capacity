"""Interpret other-name changes using installed hard dependency declarations.

This is a conservative structural graph of declared possible edges. It does
not select an alternative, enforce a version constraint, or trace execution.
"""
from collections import defaultdict
from functools import lru_cache
import re
from .archive import read, source, plans, key, DEBIAN

NAME=re.compile(r'^\s*([a-z0-9][a-z0-9.+-]*)(?=\s|:|$)')

def atoms(field):
    values=[]
    for token in re.split(r'[,|]',field):
        if not token.strip():
            continue
        m=NAME.match(token)
        if not m:
            raise ValueError(token)
        values.append(m.group(1))
    return frozenset(values)

def control(card):
    obj=dict(row.split(': ',1) for row in card.splitlines() if ': ' in row)
    n=obj['Package']
    need=atoms(obj.get('Depends',''))|atoms(obj.get('Pre-Depends',''))
    offers=atoms(obj.get('Provides',''))
    return (n,obj['Version']),(obj.get('Source',n).split()[0],need,offers)

def reach(seeds,edges):
    answer=set(seeds)
    frontier=list(answer)
    while frontier:
        p=frontier.pop()
        for neighbor in edges.get(p,()):
            if neighbor not in answer:
                answer.add(neighbor)
                frontier.append(neighbor)
    return answer

def graph(nodes):
    fwd=defaultdict(set)
    rev=defaultdict(set)
    byname=defaultdict(set)
    for n,(src,dep,providers) in nodes.items():
        byname[n].add(n)
        for a in providers:
            byname[a].add(n)
    for n,(src,dep,providers) in nodes.items():
        for a in dep:
            for v in byname.get(a,()):
                fwd[n].add(v)
                rev[v].add(n)
    return fwd,rev

def describe(series,scope,traces,h=3):
    """Resolve a structural graph for each triggered APT plan at its start."""
    profiles=read('debian-profiles' if series in DEBIAN else 'profiles')
    db=source(series,scope)
    apt=plans(series,scope,db)
    names=set().union(*(p['installed'] for k,p in profiles.items() if k.startswith(series+'-')))
    published={}
    for repo in db.values():
        for card in repo['cards']:
            if card.split('\n',1)[0][9:] not in names:
                continue
            pair,node=control(card)
            assert published.setdefault(pair,node)==node,pair
    for tr in traces:
        if tr.engine!='apt':
            continue
        profile=profiles[series+'-'+tr.profile]
        baseline={}
        for ent in profile['status'].strip().split('\n\n'):
            (n,v),record=control(ent)
            assert profile['installed'][n]==v
            baseline[n]=record
        assert baseline.keys()==profile['installed'].keys()
        for t,seed in tr.arrivals.items():
            if t+h>=tr.size:
                continue
            sec=db['security']['days'][t][-1]
            extra=(db['updates']['days'][t][-1] if scope=='both' else
                   db['base']['days'][t][-1] if series in DEBIAN else '_')
            changes=apt[key(series,sec,extra)][tr.profile]
            nodes=baseline|{n:published[n,v] for n,v in changes.items()}
            assert all(changes[n]==tr.changes[t]['delta'][n][1] for n in seed)
            fwd,rev=graph(nodes)
            direct=set().union(*(fwd[n]|rev[n] for n in seed))
            downstream=reach(seed,rev)-seed
            upstream=reach(seed,fwd)-seed
            linked=upstream|downstream
            srcs={nodes[n][0] for n in seed}
            sibling={n for n in nodes if nodes[n][0] in srcs}-seed
            touched=tr.impact(t,h)
            other=touched-seed
            union=seed|sibling|linked
            yield dict(**tr.tags,date=str(tr.days[t]),h=h,n=len(seed),install=len(nodes),
                       changed=int(bool(touched)),same=int(bool(touched&seed)),
                       other_only=int(bool(touched) and not touched&seed),
                       same_source=int(bool(other&sibling)),direct=int(bool(other&direct)),
                       dependency=int(bool(other&upstream)),dependent=int(bool(other&downstream)),
                       reachable=int(bool(other&linked)),neighborhood=len(union),
                       unrelated_to_declared=int(bool(touched) and not touched&union),
                       other='|'.join(sorted(other)),related='|'.join(sorted(other&union)))

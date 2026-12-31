#!/usr/bin/env python3
"""Optional independent MILP verification, using NumPy and SciPy.

This file imports no experiment code. It reconstructs Guarded directly,
then uses a binary decision for each possible (queue, start) pair.
The model permits any number of releases, including several per batch.
"""
from pathlib import Path
from collections import defaultdict,Counter
from datetime import date
import csv,json,lzma,argparse
import numpy as np
from scipy.optimize import milp,Bounds,LinearConstraint
from scipy.sparse import coo_matrix

ROOT=Path(__file__).resolve().parents[1]

def rows(path):
    with path.open(newline='',encoding='utf-8') as f:
        yield from csv.DictReader(f)

def workloads(path):
    jobs=defaultdict(lambda:defaultdict(dict))
    for item in rows(path/'states.csv'):
        if item['engine']!='apt':continue
        k=item['series']+'-'+item['profile']
        g=('debian' if item['series'] in ('bookworm','trixie') else
           {'security':'ubuntu','both':'expanded'}[item['scope']])
        t=date.fromisoformat(item['date']).toordinal()
        jobs[g][k][t]=(item['digest'],int(item['trigger']))
    out=defaultdict(dict)
    for g,group in jobs.items():
        for k,info in group.items():
            u,z=min(info),max(info)
            changes={t for t in range(u+1,z+1) if info[t][0]!=info[t-1][0]}
            arrivals={t for t,v in info.items() if v[1]}
            assert arrivals<=changes
            out[g][k]=u,z,changes,arrivals
    with lzma.open(ROOT/'data/advisory_dates.json.xz','rt') as f:
        prior=json.load(f)['queues']
    for k,data in prior.items():
        days={date.fromisoformat(d).toordinal() for d,uid in data['notices']}
        for g in (data['source'],'advisories'):
            out[g][k]=date.fromisoformat(data['start']).toordinal(),date.fromisoformat(
                data['end']).toordinal(),days,days
    return out

def obligations(events,requests,h,d):
    """Consume one batch at a time. Remember just its oldest request."""
    from bisect import bisect_right
    waiting=sorted(requests)
    changes=sorted(events)
    free=-1
    i=0
    limits={}
    while i<len(waiting):
        s=max(free,waiting[i])
        end=waiting[i]+d-h
        while True:
            j=bisect_right(changes,s)
            if j>=len(changes) or changes[j]>s+h or changes[j]>end:break
            s=changes[j]
        assert s<=end
        free=s+h
        while i<len(waiting) and waiting[i]<=s:
            limits[waiting[i]]=s
            i+=1
    return limits

def solve(group,h,d,tail,with_capacity,extra=0):
    var={}
    cost=[]
    days=defaultdict(list)
    slots=Counter()
    row=[]
    col=[]
    val=[]
    rhs=[]
    def add(positive,limit,negative=()):
        i=len(rhs)
        for j in positive:row.append(i);col.append(j);val.append(1.)
        for j in negative:row.append(i);col.append(j);val.append(-1.)
        rhs.append(float(limit))
    guarded=0
    forced=0
    for key,(u,z,c,a) in group.items():
        limits=obligations(c,[t for t in a if t+tail<=z],h,d)
        def changed(s):return int(any(t in c for t in range(s+1,s+h+1)))
        guarded+=sum(changed(t) for t in set(limits.values()))
        slots.update(range(u,z))
        for r,latest in limits.items():
            ids=[]
            fresh_required=not changed(latest)
            for t in range(r,latest+1):
                if (key,t) not in var:
                    var[key,t]=j=len(var)
                    cost.append(changed(t))
                    for day in range(t,t+h):days[day].append(j)
                j=var[key,t]
                # Forbid a newly stale first release. An earlier selected
                # cut would already have served this request.
                if fresh_required and cost[j]:add(ids,0,[j])
                ids.append(j)
            add(ids,1)
            forced+=all(cost[j] for j in ids)
    if with_capacity:
        for t,ids in days.items():add((),-slots[t]-min(extra,slots[t]),ids)
    n=len(cost)
    if n==0:return 0,0,0
    mat=coo_matrix((val,(row,col)),shape=(len(rhs),n)).tocsc()
    answer=milp(np.array(cost,dtype=float),integrality=np.ones(n,dtype=int),
                bounds=Bounds(0,1),constraints=LinearConstraint(mat,np.array(rhs),np.inf),
                options={'mip_rel_gap':0.0,'presolve':True})
    assert answer.success and answer.status==0,answer.message
    sol=np.rint(answer.x)
    assert (np.abs(sol-answer.x)<1e-6).all() and (mat@sol>=np.array(rhs)).all()
    price=round(sol@np.array(cost))
    assert abs(price-answer.fun)<1e-6 and abs(price-answer.mip_dual_bound)<1e-6
    return price,guarded,forced

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path,default=ROOT/'results')
    p.add_argument('--all-reserves',action='store_true',help='also test each additional shared capacity')
    args=p.parse_args()
    pools=workloads(args.results)
    count=Counter()
    for r in rows(args.results/'promises.csv'):
        g=r['group']
        for cap in (True,False):
            price,base,exposure=solve(pools[g],int(r['h']),int(r['d']),
                                      7 if r['panel']=='original' else 28,cap)
            assert price==int(r['fleet_min' if cap else 'full_min']),(r,price)
            assert base==int(r['guarded']) and exposure==int(r['full_charged_min'])
        count[g]+=1
        if count[g]==74:print(g,'verified',count[g],flush=True)
    assert count==Counter({k:74 for k in pools}) and len(pools)==6
    print('Verified',sum(count.values()),'comparisons and',2*sum(count.values()),'optimal solutions.')
    if args.all_reserves:
        n=0
        for r in rows(args.results/'reserve.csv'):
            if r['policy']!='shield' or not int(r['extra']):continue
            price,_,_=solve(pools[r['group']],int(r['h']),int(r['d']),
                           7 if r['panel']=='original' else 28,True,int(r['extra']))
            assert price==int(r['promised_min']),(r,price)
            n+=1
        print('Verified',n,'additional reserve levels.')

if __name__=='__main__':main()

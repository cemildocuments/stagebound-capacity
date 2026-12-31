"""Exact offline controls with the per-request release dates of Guarded.

One job per Guarded promotion is sufficient for minimizing approval count.
Keep just the cut covering the last arrival of the batch. It also covers
the others, since their Guarded completion is common. Distinct batches
have disjoint start windows. Current batches only admit current cuts.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from bisect import bisect_right
from .schedule import Run,changed_starts,certificate
from .capacity import assignments,audit_trial

def domains(queues,base,h):
    jobs={}
    tight_requests=0
    independent=0
    for q in queues:
        run=base[q.name]
        arrivals=sorted(q.latest)
        bad=changed_starts(q.changes,h)
        dates={}
        i=0
        for s in run.cuts:
            j=bisect_right(arrivals,s)
            assert i<j and all(s<=q.latest[a] for a in arrivals[i:j])
            dates.update((a,s) for a in arrivals[i:j])
            choices={v:int(v in bad) for v in range(arrivals[j-1],s+1)
                     if s in bad or v not in bad}
            assert s in choices
            jobs[q.name,s]=choices
            i=j
        assert i==len(arrivals)
        _,forced,disjoint=certificate(q.changes,dates,h)
        tight_requests+=len(forced)
        independent+=len(disjoint)
    assert sum(min(d.values()) for d in jobs.values())==independent
    return jobs,independent,tight_requests

def bits(v):
    while v:
        b=v&-v
        yield b.bit_length()-1
        v-=b

def reduce_options(options,keep):
    """On potentially binding days only, discard dominated choices."""
    kept=[]
    for c,s,w in sorted(((c,s,w&keep) for c,s,w in options),
                        key=lambda t:(t[0],t[2].bit_count(),-t[1])):
        if not any(d<=c and (u&w)==u for d,_,u in kept):
            kept.append((c,s,w))
    return kept

def components(data):
    by_day=defaultdict(list)
    days={}
    for j,opts in data.items():
        w=0
        for _,_,v in opts:w|=v
        days[j]=list(bits(w))
        for t in days[j]:by_day[t].append(j)
    unseen=set(data)
    for j in data:
        if j not in unseen:continue
        unseen.remove(j)
        linked=[j]
        for i in linked:
            for t in days[i]:
                for l in by_day.pop(t,()):
                    if l in unseen:
                        unseen.remove(l)
                        linked.append(l)
        yield {l:data[l] for l in linked}

def search(jobs,room,audit):
    """Select one option per job under day capacities. Return a certificate."""
    audit['nodes']+=1
    done={}
    room=dict(room)
    while jobs:
        possible=Counter()
        mandatory=Counter()
        common={}
        for j,opts in jobs.items():
            if not opts:return None
            union=0
            shared=opts[0][2]
            for _,_,w in opts:
                union|=w
                shared&=w
            common[j]=shared
            possible.update(bits(union))
            mandatory.update(bits(shared))
        if any(v>room[t] for t,v in mandatory.items()):return None
        binding={t for t,v in possible.items() if v>room[t]}
        keep=sum(1<<t for t in binding)
        for t in binding:room[t]-=mandatory[t]
        full=sum(1<<t for t in binding if room[t]==0)
        new={}
        reduced=False
        for j,opts in jobs.items():
            choices=reduce_options(opts,keep&~common[j])
            choices=[v for v in choices if not (v[2]&full)]
            if not choices:return None
            if len(choices)==1:
                done[j]=choices[0]
                for t in bits(choices[0][2]):
                    room[t]-=1
                    if room[t]<0:return None
                reduced=True
            else:
                new[j]=choices
                if len(choices)<len(opts):reduced=True
        jobs=new
        if not reduced:break
    if not jobs:return done
    parts=list(components(jobs))
    if len(parts)>1:
        for part in parts:
            res=search(part,room,audit)
            if res is None:return None
            done.update(res)
        return done
    audit['largest']=max(audit['largest'],len(jobs))
    cost_floor=sum(min(v[0] for v in opts) for opts in jobs.values())
    chosen=min(jobs,key=lambda j:(len(jobs[j]),j))
    best=None
    price=None
    for val in jobs[chosen]:
        if price is not None and cost_floor+val[0]-jobs[chosen][0][0]>=price:continue
        attempt=search({**jobs,chosen:[val]},room,audit)
        if attempt is None:continue
        cost=sum(v[0] for v in attempt.values())
        if best is None or cost<price:
            price=cost
            best=attempt
            if cost==cost_floor:break
    return None if best is None else {**done,**best}

def optimum(jobs,h,slots):
    """Daily slot capacities are a list, indexed from day zero."""
    possible=Counter()
    for d in jobs.values():possible.update(range(min(d),max(d)+h))
    binding={t:n for t,n in enumerate(slots) if possible[t]>n}
    keep=sum(1<<t for t in binding)
    w=(1<<h)-1
    sets={key:[(value,s,(w<<s)&keep) for s,value in options.items()] for key,options in jobs.items()}
    audit=Counter(nodes=0,largest=0)
    answer=search(sets,binding,audit)
    assert answer is not None and answer.keys()==jobs.keys()
    starts={k:v[1] for k,v in answer.items()}
    load=Counter()
    for k,s in starts.items():
        assert s in jobs[k] and jobs[k][s]==answer[k][0]
        load.update(range(s,s+h))
    assert all(v<=slots[t] for t,v in load.items())
    return sum(jobs[k][s] for k,s in starts.items()),starts,dict(audit)

def certify(queues,base,h,slots):
    jobs,lo,exposed=domains(queues,base,h)
    same,cuts,audit=optimum(jobs,h,slots)
    assert same>=lo
    for q in queues:
        orig=base[q.name]
        run=Run.finished([cuts[q.name,s] for s in orig.cuts],h)
        assert audit_trial(run,q.changes,q.latest,h,q.end,2)
        for x,y in zip(assignments(orig,q.changes,q.latest,h),
                       assignments(run,q.changes,q.latest,h),strict=True):
            assert x[0]==y[0] and y[1]<=x[1] and y[2]<=x[2]
    info=dict(full_min=lo,full_charged_min=exposed,fleet_min=same,batches=len(jobs),
              variables=sum(map(len,jobs.values())),**audit)
    return info,cuts

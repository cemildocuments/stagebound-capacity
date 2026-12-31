"""Capacity and transfer checks. Synthetic outcomes use no estimated event model."""
from __future__ import annotations
from collections import Counter
from itertools import product
from random import Random
from datetime import timedelta
from .pool import History,check_pool,replay,Pool
from .capacity import arm,guarded_by_batch,backward,metrics,limits
from .schedule import single,score,stagebound,certificate
from .comparisons import cohort

# Each input word ends in a quiet tail, long enough for the final deadline.
DESIGNS=(
    ('pair3',6,2,2,(0,1,2),True),
    ('pair2',8,3,3,(0,2),True),
    ('idle',10,3,5,(0,1,2),False),
)
ARMS=(('shield',None,False),('shield',1,True),('eager',None,False))
FIELDS=('faster','slower','spared','new_charged','avoided','work_delta','attempt_delta','bill')
CASES=('gain','harm','saved_no_extra_work','earlier_no_extra_work',
       'extra_work','no_benefit_extra_work','more_approvals','recall','any_loan')

def lane(name,word,h,p):
    end=len(word)-1+p-1+h
    return History(name,0,end,{i for i,r in enumerate(word) if r},
                   {i:i+p-1 for i,r in enumerate(word) if r==2})

def record(c,info):
    c['cases']+=1
    for k in FIELDS:c[k]+=info[k]
    gain=info['avoided']>0
    harm=info['slower']>0 or info['new_charged']>0
    extra=info['work_delta']>0
    flags=(gain,harm,gain and not extra,info['faster']>0 and not extra,extra,
           extra and not gain and not info['faster'] and not info['spared'],
           info['avoided']<0,info['recalls']>0,info['bill']>0)
    for k,v in zip(CASES,flags,strict=True):c[k]+=int(v)

def counts():
    return {label:Counter({k:0 for k in ('cases',)+FIELDS+CASES})
            for label in ('shield','net1','eager')}

def inspect(qs,h,p,hist,base=None):
    if base is None:base={q.name:single(q.changes,q.latest,h,q.end,'guarded') for q in qs}
    for label,(rule,budget,recycle) in zip(hist,ARMS,strict=True):
        pp=replay(qs,h,p,rule,budget,recycle=recycle)
        info,_,_=check_pool(pp,qs,h,base)
        record(hist[label],info)
        if label!='eager':
            assert info['slower']==info['new_charged']==0 and info['avoided']>=0
        if label=='net1':assert info['max_delta']<=1

def finite(job):
    index,block,blocks=job
    tag,n,h,p,alphabet,both=DESIGNS[index]
    hist=counts()
    def precompute(name,word):
        q=lane(name,word,h,p)
        base=single(q.changes,q.latest,h,q.end,'guarded')
        return q,base
    second=[precompute('b',seq) for seq in product(alphabet,repeat=n)] if both else [
        precompute('b',(0,)*n)]
    for i,seq in enumerate(product(alphabet,repeat=n)):
        if i%blocks!=block:continue
        a,ga=precompute('a',seq)
        for b,gb in second:
            inspect((a,b),h,p,hist,{'a':ga,'b':gb})
    return hist

def merge(index,parts):
    key,n,h,p,alphabet,both=DESIGNS[index]
    total=counts()
    for part in parts:
        for label,c in part.items():total[label].update(c)
    for label,c in total.items():
        assert c['cases']==len(alphabet)**(n*(1+int(both)))
        yield dict(design=key,ticks=n,h=h,p=p,policy=label,**c)

def family(seed,number):
    """Vary horizons, activity boundaries, background changes and budgets."""
    r=Random(seed)
    hist=counts()
    for _ in range(number):
        h=r.randint(1,10)
        p=r.randint(h,h+11)
        n=r.randint(5,120)+p+h
        m=r.randint(1,6)
        prob=r.uniform(.05,.95)
        qs=[]
        for j in range(m):
            start=r.randrange(0,(n-p-h)//2)
            end=r.randrange(start+p+h,n+1)
            changes={t for t in range(start,end+1) if r.random()<prob}
            ratio=r.random()
            latest={t:t+p-1 for t in sorted(changes) if t+p-1+h<=end and r.random()<ratio}
            qs.append(History(str(j),start,end,changes,latest))
        inspect(qs,h,p,hist)
        full=replay(qs,h,p,reserve=len(qs))
        stat=check_pool(full,qs,h)[0]
        from .promises import domains
        _,e,j=domains(qs,{k:x.baseline for k,x in full.lanes.items()},h)
        assert (stat['exceptions'],stat['charged'])==(e,j)
        # Check the partial input interface separately on a common prefix.
        t=r.randint(0,max(q.end for q in qs))
        budget=r.randint(0,20)
        before=Pool([q.name for q in qs],h,p,'shield',budget,recycle=True)
        for day in range(t+1):
            before.step(day,{q.name:1+(day in q.latest) if day in q.changes else 0
                             for q in qs if q.start<=day<=q.end},
                        [q.name for q in qs if q.end==day])
        ref=replay(qs,h,p,'shield',budget,recycle=True)
        check_pool(ref,qs,h)
        assert ref.days[:t+1]==before.days
        for key,x in before.lanes.items():
            tr=ref.lanes[key].run
            assert x.run.cuts==[s for s in tr.cuts if s+h<=t]
            occupied=sorted(x.run.attempts+[(s,t+1) for s in (x.physical,x.spare) if s is not None])
            assert occupied==[(s,min(e,t+1)) for s,e in tr.attempts if s<=t]
    return [dict(seed=seed,policy=name,**c) for name,c in hist.items()]

def independent(seed,number):
    """Exercise the heap and event dispatchers on variable relative deadlines."""
    r=Random(seed)
    checked=0
    for _ in range(number):
        h=r.randint(1,10)
        n=r.randint(1,120)
        rate=r.random()
        ch={t for t in range(n) if r.random()<rate}
        request=r.random()
        v={t:t+r.randint(0,14) for t in sorted(ch) if r.random()<request}
        m,k=limits(h,min((l-a+1 for a,l in v.items()),default=1))
        end=n+14+h
        exact=stagebound(ch,v,h)
        e=len(certificate(ch,v,h)[2])
        off=backward(ch,v,h)
        assert off.peak<=m and score(off,ch,v,h,end)['exceptions']==e
        assert not score(off,ch,v,h,end)['missed']
        for cap in sorted({1,2,m,k}):
            run=arm(ch,v,h,cap,end)
            assert run==guarded_by_batch(ch,v,h,cap,end) and run.peak<=cap
            if cap==1:assert run==single(ch,v,h,end,'guarded')
            if cap>=k:assert (run.cuts,run.attempts)==(exact.cuts,exact.attempts)
            if cap>=m:assert not score(run,ch,v,h,end)['missed']
            checked+=1
    return dict(seed=seed,cases=number,comparisons=checked)

def perturb(job):
    """Insert one non-request event, one observable quiet template-day at a time."""
    epoch,data,index,block,blocks=job
    h,p=3,5
    queues=cohort(data,h,7,7)
    orig=queues[index]
    base={q.name:single(q.changes,q.latest,h,q.end,'guarded') for q in queues}
    other=[q for q in queues if q is not orig]
    other_optimum=sum(len(certificate(q.changes,q.latest,h)[2]) for q in other)
    other_work=sum(stagebound(q.changes,q.latest,h).work for q in other)
    other_g=sum(len(set(base[q.name].cuts)&{t for v in q.changes for t in range(v-h,v)})
                for q in other)
    other_gw=sum(base[q.name].work for q in other)
    records=[]
    quiet=[v for v in range(orig.start+1,orig.end+1) if v not in orig.changes]
    for t in quiet[block::blocks]:
        x=orig.changes|{t}
        q=History(orig.name,orig.start,orig.end,x,orig.latest)
        queues[index]=q
        se=stagebound(x,q.latest,h)
        minimum=other_optimum+len(certificate(x,q.latest,h)[2])
        g=base[q.name]=single(x,q.latest,h,q.end,'guarded')
        guarded=other_g+score(g,x,q.latest,h,q.end)['exceptions']
        assert score(se,x,q.latest,h,q.end)['exceptions']==minimum-other_optimum
        result=replay(queues,h,p)
        stats,_,_=check_pool(result,queues,h,base)
        assert guarded-stats['exceptions']==stats['avoided'] and minimum<=stats['exceptions']
        records.append(dict(queue=q.name,added=str(epoch+timedelta(days=t)),minimum=minimum,
            fixed=guarded,protected=stats['exceptions'],fixed_work=other_gw+g.work,
            protected_work=stats['work'],exact_work=other_work+se.work,
            faster=stats['faster'],spared=stats['spared'],bill=stats['bill']))
    return records


def indistinguishable():
    """Each row describes two daily histories with the same observed prefix.

    With h divisible by p, arbitrarily long common prefixes force opposite
    choices for the promotion on day h. Test the forced actions with a
    separate dynamic program under one or two available slots.
    """
    for m,p in product((1,2),(2,3,4,5)):
        h=m*p
        for forecast in (0,1,7,28,90,365):
            k=(1+(h+forecast)//h)*m
            t=k*p
            assert t>h+forecast
            dense=set(range(t+p))
            sparse=set(range(t+1))|{t+h+1}
            assert dense & set(range(h+forecast+1))==sparse & set(range(h+forecast+1))
            out={}
            for key,acts in [('dense',dense),('sparse',sparse)]:
                v={a:a+p-1 for a in acts}
                q=backward(acts,v,h)
                assert q.peak<=m
                assert len(certificate(acts,v,h)[2])==k
                assert (0 in q.cuts)==(key=='sparse')
                # Any optimum needs k exceptions and exactly one per
                # disjoint witness window. Constrain the decision at day h.
                for first in (0,1):
                    obj=restricted(acts,v,h,m,first)
                    assert (obj==k)==(first==int(key=='sparse'))
                    out[key+('_use' if first else '_omit')]=obj
            yield dict(h=h,p=p,slots=m,lookahead=forecast,common_through=t,minimum=k,**out)


def restricted(changes,latest,h,m,first):
    """Minimum under a required or forbidden cut at zero. -1 means infeasible."""
    from bisect import bisect_right
    a=sorted(latest)
    n=max(latest.values())+1
    by_end={-1:{(-h,)*m:0}}
    best=len(a)+1
    for v in range(-1,n):
        if v not in by_end:continue
        i=bisect_right(a,v)
        if i==len(a):
            best=min(best,min(by_end[v].values()))
            continue
        for state,cost in by_end[v].items():
            for s in range(max(a[i],state[0]+h),latest[a[i]]+1):
                if v==-1 and int(s==0)!=first:continue
                k=state[1:]+(s,)
                f=by_end.setdefault(s,{})
                price=int(any(x in changes for x in range(s+1,s+h+1)))
                f[k]=min(cost+price,f.get(k,len(a)+1))
    return best if best<=len(a) else -1

def contested():
    """Two locked queues and one lender. Only one of the queues needs the loan."""
    from .promises import certify
    for h in range(2,9):
        for p in range(h,h+6):
            end=2*p+h-1
            prefix=set(range(p+1))
            background=set(range(p+h+1,end+1))
            for target in ('a','b'):
                qs=[History(k,0,end,prefix|(background if k==target else set()),
                     {t:t+p-1 for t in prefix}) for k in ('a','b')]
                qs.append(History('c',0,end,set(),{}))
                base={q.name:single(q.changes,q.latest,h,end,'guarded') for q in qs}
                info,starts=certify(qs,base,h,[3]*end+[0])
                assert info['fleet_min']==info['full_min']==2
                assert starts[target,base[target].cuts[-1]]==p
                row=dict(h=h,p=p,target=target,optimum=2)
                for label,reverse,reserve in [('oldest',False,0),('reverse',True,0),('extra',False,1)]:
                    plan=replay(qs,h,p,reverse=reverse,reserve=reserve)
                    m=check_pool(plan,qs,h,base)[0]
                    row[label]=m['exceptions']
                assert row['extra']==2 and row['oldest']+row['reverse']==5
                yield row

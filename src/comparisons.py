"""Paired experiments. The panel is reconstructed from the original solver states."""
from datetime import date,timedelta
from collections import defaultdict,Counter
from .schedule import stagebound,single,score,certificate,oracle,changed_starts
from .capacity import (two_slot_min,arm,guarded_by_batch,limits,metrics,backward,
                       audit_trial,assignments)
from .pool import History,check_pool,replay
from .promises import certify,domains,optimum

GROUPS=('ubuntu','expanded','debian')
MODES=(('fixed','fixed',0,False,False),('eager','eager',None,False,False),
       ('shield','shield',None,False,False),('reverse','shield',None,True,False),
       ('youngest','shield',None,False,True),
       ('one','shield',1,False,False),('four','shield',4,False,False),
       ('sixteen','shield',16,False,False))
CREDITS={'net0':0,'net1':1,'net2':2,'net4':4,'net8':8,'net16':16,'net32':32,'net':None}
MODES+=tuple((key,'shield',value,False,False) for key,value in CREDITS.items())
FILTERS=('late','critical','both')
MODES+=tuple((key,'shield',None,False,False) for key in FILTERS)
RULES=('pin','strict','once','early','full')


def scenarios():
    yield 'original',3,7,7
    for h in (1,2,3,4,5,6,7,10,14):
        for d in [*range(h,15),21,28]:
            yield 'matched',h,d,28


def read_histories(states,group):
    rows=defaultdict(list)
    for r in states:
        if r['engine']!='apt':continue
        cat='debian' if r['series'] in ('bookworm','trixie') else (
            'ubuntu' if r['scope']=='security' else 'expanded')
        if cat!=group:continue
        rows[r['series']+'-'+r['profile']].append(r)
    assert len(rows)==(2 if group=='debian' else 6)
    epoch=min(date.fromisoformat(v[0]['date']) for v in rows.values())
    histories=[]
    for name,items in sorted(rows.items()):
        start=(date.fromisoformat(items[0]['date'])-epoch).days
        changes=set()
        triggers=set()
        for i,x in enumerate(items):
            t=start+i
            assert date.fromisoformat(x['date'])==epoch+timedelta(days=t)
            assert int(x['change'])==int(i>0 and items[i-1]['digest']!=x['digest'])
            if int(x['change']):changes.add(t)
            if int(x['trigger']):triggers.add(t)
        assert triggers<=changes
        histories.append((name,start,t,changes,triggers))
    return epoch,histories


def cohort(data,h,d,tail):
    return [History(k,s,z,c,{t:t+d-h for t in a if t+tail<=z})
            for k,s,z,c,a in data]


def per_queue(q,h,p):
    x,r,z=q.changes,q.latest,q.end
    m,k=limits(h,p)
    minimum=len(certificate(x,r,h)[2])
    past=backward(x,r,h)
    ref=stagebound(x,r,h)
    assert past.peak<=m and ref.peak<=k
    for trial in (past,ref):
        a=score(trial,x,r,h,z)
        assert a['exceptions']==minimum and not a['missed']
    prev=oracle(x,r,h,serial=True)
    value=-1 if prev is None else score(prev,x,r,h,z)['exceptions']
    if m==1:assert value==minimum
    rows=[]
    g=single(x,r,h,z,'guarded')
    for cap in sorted({1,2,m,k}):
        bound=minimum if cap>=m else value if cap==1 else two_slot_min(x,r,h)
        for rule in RULES:
            run=arm(x,r,h,cap,z,rule)
            assert audit_trial(run,x,r,h,z,cap)
            a=metrics(run,x,r,h,z)
            if cap==1 and rule in ('full','strict','pin'):
                other=g if rule=='full' else single(x,r,h,z,dict(strict='restart',pin='immediate')[rule])
                assert run==other
            if rule=='full':
                assert run==guarded_by_batch(x,r,h,cap,z)
                if cap>=k:assert run.cuts==ref.cuts and run.attempts==ref.attempts
                if cap>=m:assert not a['missed']
            if not a['missed']:assert a['exceptions']>=bound>=minimum
            rows.append(dict(queue=q.name,slots=cap,rule=rule,minimum=minimum,
                serial_optimum=value,cap_optimum=bound,feasible_slots=m,exact_slots=k,**a))
    return rows,g


def historical(job):
    group,epoch,data,scenario=job
    panel,h,d,tail=scenario
    p=d-h+1
    queues=cohort(data,h,d,tail)
    header=dict(group=group,panel=panel,h=h,d=d,p=p)
    out=defaultdict(list)
    base={}
    for q in queues:
        records,base[q.name]=per_queue(q,h,p)
        out['capacity'].extend(dict(**header,**r) for r in records)
    if p<h:return out
    def day(t):return str(epoch+timedelta(days=t))
    load=Counter()
    exact={}
    for q in queues:
        exact[q.name]=stagebound(q.changes,q.latest,h)
        for s,e in exact[q.name].attempts:load.update(range(s,e))
    active=[sum(q.start<=t<q.end for q in queues) for t in range(max(q.end for q in queues)+1)]
    excess=[max(0,load[t]-n) for t,n in enumerate(active)]
    required=max(excess)
    assert required<=max(active)
    fixed_cap={}
    promises,witness=certify(queues,base,h,active)
    unrestricted=sum(len(certificate(q.changes,q.latest,h)[2]) for q in queues)
    assert promises['full_min']>=unrestricted
    if group not in ('usn','dsa'):
        for (key,s),v in sorted(witness.items()):
            out['promise_cuts'].append(dict(**header,queue=key,fixed=day(s),chosen=day(v)))
    for label,mode,budget,reverse,young in MODES:
        pooled=replay(queues,h,p,mode,budget,reverse,young,label in CREDITS,
                      label in ('late','both'),label in ('critical','both'))
        totals,loans,diff=check_pool(pooled,queues,h,base)
        out['fleet'].append(dict(**header,policy=label,**totals))
        if label in ('shield','eager'):fixed_cap[label]=(totals,pooled)
        if label in ('eager','shield','net1','net2','net4','net'):
            for key,s,t,cause in loans:
                out['loans'].append(dict(**header,policy=label,queue=key,
                    start=day(s),stop=day(t),ticks=t-s,reason=cause))
            for key,a,u,v,x,y in diff:
                out['effects'].append(dict(**header,policy=label,queue=key,
                     request=day(a),fixed=day(u+h),released=day(v+h),
                     days_saved=u-v,fixed_exception=x,exception=y))
        if label in ('fixed','eager','shield','net1','net2','net4','net'):
            for q in queues:
                lane=pooled.lanes[q.name]
                detail=metrics(lane.run,q.changes,q.latest,h,q.end)
                out['fleet_by_queue'].append(dict(**header,policy=label,queue=q.name,
                    borrowed=sum(t-s for s,t,_ in lane.loans),**detail))
        if label=='shield':
            log=Counter()
            for t,(n,v,r,b,blocked) in enumerate(pooled.days):
                if blocked or b or v!=r:
                    out['occupancy'].append(dict(**header,date=day(t),
                        capacity=n,guarded=v,actual=r,borrowed=b,blocked=blocked))
                log['blocked']+=blocked
                log['contention']+=int(blocked>n-v)
            out['sharing'].append(dict(**header,**log))
    feasible=promises['fleet_min']
    options=domains(queues,base,h)[0]
    for extra in range(max(active)+1):
        if extra and feasible>promises['full_min']:
            value,_,_=optimum(options,h,[n+min(n,extra) for n in active])
            assert promises['full_min']<=value<=feasible
            feasible=value
        for mode in ('shield','eager'):
            if extra==0:
                stats,plan=fixed_cap[mode]
            else:
                plan=replay(queues,h,p,mode,reserve=extra)
                stats=check_pool(plan,queues,h,base)[0]
            matches=all((x.run.cuts,x.run.attempts)==(exact[k].cuts,exact[k].attempts)
                        for k,x in plan.lanes.items())
            if mode=='eager':assert matches==(extra>=required),(header,extra,required)
            else:
                assert stats['exceptions']>=feasible
                assert stats['charged']>=promises['full_charged_min']
                if not extra:assert stats['exceptions']>=promises['fleet_min']
                if extra==max(active):
                    assert stats['exceptions']==promises['full_min']==feasible,(header,stats,promises)
                    assert stats['charged']==promises['full_charged_min'],(header,stats,promises)
                    fixed,protected=fixed_cap['shield']
                    out['promises'].append(dict(**header,unrestricted=unrestricted,**promises,
                       protected=fixed['exceptions'],guarded=fixed['exceptions']+fixed['avoided'],
                       full_protected_work=stats['work'],full_protected_faster=stats['faster']))
            out['reserve'].append(dict(**header,policy=mode,extra=extra,
                peak_queues=max(active),promised_min=feasible,exact_reserve=required,exact_over_days=sum(x>0 for x in excess),
                exact_over_work=sum(excess),same_trace=int(matches),**stats))
    return out

NOTICES=('advisories','usn','dsa')

def notice_histories(group):
    """Independent of plan selection. Calendar days with >=1 notice per release."""
    from .archive import read
    assert group in NOTICES
    data=read('advisory_dates')
    assert data['source']['usn_sha256']==read('notices')['source']['all_usn_sha256']
    epoch=date(2012,5,1)
    day=lambda s:(date.fromisoformat(s)-epoch).days
    info=[]
    histories=[]
    for key,r in sorted(data['queues'].items()):
        if group!='advisories' and group!=r['source']:continue
        s,z=day(r['start']),day(r['end'])
        assert 910<=z-s+1<=920
        assert r['notices']==sorted(r['notices'])
        changes={day(d) for d,_ in r['notices']}
        assert min(changes)>=s and max(changes)<=z
        assert len({uid for _,uid in r['notices']})==len(r['notices'])
        histories.append((key,s,z,changes,changes))
        info.append(dict(queue=key,source=r['source'],start=r['start'],end=r['end'],
                         days=z-s+1,notices=len(r['notices']),events=len(changes),
                         full=sum(t+7<=z for t in changes),matched=sum(t+28<=z for t in changes)))
    assert len(histories)==dict(advisories=9,usn=5,dsa=4)[group]
    return epoch,histories,info

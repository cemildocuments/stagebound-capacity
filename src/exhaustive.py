"""Check every short history against direct enumeration of cut subsets.

At each possible arrival: no change, a background change, an immediate
start deadline, or the latest start min(day+3, last admissible start).
Duplicate choices on the final start day are collapsed. Later days admit
only a background change or no change. No interval-stabbing shortcut is
used to calculate the reference optimum.
"""
from itertools import product, combinations
from .effort import obligations,check_prefixes
from .capacity import limits,backward,two_slot_min,arm,guarded_by_batch


def hindsight(acts,latest,h,allowed,minimum):
    p=min((sum(allowed is None or t in allowed for t in range(a,v+1))
           for a,v in latest.items()),default=1)
    r=backward(acts,latest,h,allowed)
    assert allowed is None or set(r.cuts)<=allowed
    end=max(latest.values(),default=0)+h
    assert r.peak<=limits(h,p)[0]
    assert objective(r,acts,latest,h,end)[0]==minimum
    return r

from .standby import check as check_standby
from .retention import evaluate as hold_scores
from .schedule import stagebound, verify, single, score, oracle, certificate

def optimum(candidates,acts,latest,h):
    """Return lexicographic optimum separately with one and unlimited slots."""
    best=None
    serial=None
    for cuts,respects in candidates:
        lag=0
        for a,b in latest.items():
            s=next((x for x in cuts if a<=x<=b),None)
            if s is None:
                break
            lag+=s+h-a
        else:
            stale=sum(any(s<q<=s+h for q in acts) for s in cuts)
            triple=(stale,len(cuts),lag)
            if best is None or triple<best:best=triple
            if respects and (serial is None or triple<serial):serial=triple
    return best,serial

def objective(run,acts,latest,h,end):
    if run is None:return None
    scores=score(run,acts,latest,h,end)
    assert scores['missed']==0
    return (scores['exceptions'],scores['promotions'],scores['delay'])

def check(args):
    n,h=args
    last=n-1-h
    slots=range(last+1)
    candidates=[(cuts,all(b-a>=h for a,b in zip(cuts,cuts[1:])))
                for k in range(last+2) for cuts in combinations(slots,k)]
    # -2: unchanged, -1: background, otherwise the last possible cut.
    domain=[sorted(set([-2,-1,i,min(i+3,last)])) for i in slots]+[[-2,-1]]*h
    traces=forced=one_infeasible=gap=peak=nonempty=heterogeneous=0
    lead_cases=standby_alerts=unused=0
    for trace in product(*domain):
        acts=[i for i,x in enumerate(trace) if x!=-2]
        latest={i:x for i,x in enumerate(trace) if x>=0}
        traces+=1
        nonempty+=bool(latest)
        heterogeneous+=len({v-k for k,v in latest.items()})>1
        opt,serial=optimum(candidates,acts,latest,h)
        hindsight(acts,latest,h,None,opt[0])
        out=stagebound(acts,latest,h)
        verify(out,acts,latest,h)
        assert objective(out,acts,latest,h,n-1)[0]==opt[0]
        for lead in range(1,h+1):
            alternate,alerts,proof=check_standby(out,acts,latest,h,lead)
            metric=objective(alternate,acts,latest,h,n-1)
            assert metric[0]==opt[0]
            hold=hold_scores(out,acts,latest,h,lead)
            assert hold['hold_alerts']==len(alerts)
            assert hold['hold_delay']<=metric[2]
            lead_cases+=1
            standby_alerts+=len(alerts)
            unused+=len(alerts)-opt[0]
        assert objective(oracle(acts,latest,h),acts,latest,h,n-1)==opt
        assert objective(oracle(acts,latest,h,serial=True),acts,latest,h,n-1)==serial
        imp,bad,cert=certificate(acts,latest,h)
        assert not imp and len(cert)==opt[0]
        strict=single(acts,latest,h,n-1,'restart')
        assert score(strict,acts,latest,h,n-1)['missed']==len(bad)
        forced+=opt[0]>0
        one_infeasible+=serial is None
        gap+=serial is not None and serial[0]>opt[0]
        peak=max(peak,out.peak)
    return dict(days=n,h=h,traces=traces,nonempty=nonempty,heterogeneous=heterogeneous,
                subsets=traces*len(candidates),require_exception=forced,
                serial_infeasible=one_infeasible,serial_penalty=gap,peak=peak,
                lead_cases=lead_cases,standby_alerts=standby_alerts,unused=unused)

def calendars(args):
    """Enumerate every subset of opening days and every short event history."""
    n,h=args
    last=n-1-h
    offsets=range(last+1)
    domain=[sorted(set([-2,-1,i,min(i+2,last)])) for i in offsets]+[[-2,-1]]*h
    total=possible=subsets=peak=0
    starts=quiet=impossible=more=gap=0
    for size in range(last+2):
        for dates in combinations(offsets,size):
            allowed=set(dates)
            sets=[(c,all(b-a>=h for a,b in zip(c,c[1:])))
                  for j in range(size+1) for c in combinations(dates,j)]
            for trace in product(*domain):
                acts=[i for i,x in enumerate(trace) if x!=-2]
                latest={i:x for i,x in enumerate(trace) if x>=0}
                total+=1
                subsets+=len(sets)
                opt,serial=optimum(sets,acts,latest,h)
                imp,forced,cert=certificate(acts,latest,h,allowed)
                assert objective(oracle(acts,latest,h,allowed=allowed),acts,latest,h,n-1)==opt
                assert objective(oracle(acts,latest,h,True,allowed),acts,latest,h,n-1)==serial
                assert bool(imp)==(opt is None)
                if imp:
                    try:
                        stagebound(acts,latest,h,allowed)
                    except ValueError:
                        continue
                    raise AssertionError('missed infeasible calendar')
                possible+=1
                hindsight(acts,latest,h,allowed,opt[0])
                out=stagebound(acts,latest,h,allowed)
                verify(out,acts,latest,h,allowed)
                assert objective(out,acts,latest,h,n-1)[0]==opt[0]==len(cert)
                peak=max(peak,out.peak)
                w=obligations(out,acts,latest,h,allowed)
                req,cur,inf,pen=check_prefixes(out,acts,latest,h,allowed)
                assert req==w['starts']==inf+pen and cur==w['quiet']
                starts+=req
                quiet+=cur
                impossible+=inf
                more+=pen
                gap+=int(w['gap']>0)
    return dict(days=n,h=h,histories_calendars=total,feasible=possible,subsets=subsets,peak=peak,
                required_starts=starts,current=quiet,excluded_infeasible=impossible,
                excluded_costlier=more,effort_gap=gap)

def charged(args):
    """Check the second objective on all short constant-width histories.

    Every tick has three options (nothing, background, request). Later clock
    ticks beyond the final request have no events. Include every p from
    1 to 5 and enumerate each admissible cut subset explicitly.
    """
    n,h,p=args
    slots=range(n+p-1)
    possible=[c for k in range(n+p) for c in combinations(slots,k)]
    total=count=forced_total=online_total=0
    worst=0
    for changes in product(range(3),repeat=n):
        acts=[i for i,category in enumerate(changes) if category]
        latest={i:i+p-1 for i,category in enumerate(changes) if category==2}
        total+=1
        invalid={s for s in slots if any(s<q<=s+h for q in acts)}
        best=pair=None
        for cuts in possible:
            charged_count=delay=0
            for a,b in latest.items():
                start=next((s for s in cuts if a<=s<=b),None)
                if start is None:
                    break
                delay+=start+h-a
                charged_count+=int(start in invalid)
            else:
                objective=(sum(s in invalid for s in cuts),charged_count,len(cuts),delay)
                if best is None or objective<best:
                    best=objective
                if (pair is None or objective[0]<pair) and all(
                        cuts[j+2]-cuts[j]>=h for j in range(len(cuts)-2)):
                    pair=objective[0]
        exact=oracle(acts,latest,h,protect=True)
        sb=stagebound(acts,latest,h)
        def cost(cuts):
            starts=[next(s for s in cuts if s>=a) for a in latest]
            return (sum(s in invalid for s in cuts),sum(s in invalid for s in starts),
                    len(cuts),sum(s+h-a for s,a in zip(starts,latest)))
        _,forced,disjoint=certificate(acts,latest,h)
        assert best==cost(exact.cuts)
        assert two_slot_min(acts,latest,h)==(-1 if pair is None else pair)
        assert cost(hindsight(acts,latest,h,None,best[0]).cuts)[:2]==best[:2]
        m,k=limits(h,p)
        end=n+p+h-2
        for cap in {1,2,m,k}:
            g=arm(acts,latest,h,cap,end)
            assert g==guarded_by_batch(acts,latest,h,cap,end) and g.peak<=cap
            if cap==1:assert g==single(acts,latest,h,end,'guarded')
            if cap>=m:assert not score(g,acts,latest,h,end)['missed']
            if cap>=k:assert (g.cuts,g.attempts)==(sb.cuts,sb.attempts)
        assert best[0]==len(disjoint) and best[1]==len(forced)
        e,j,_,_=cost(sb.cuts)
        assert e==best[0] and best[1]<=j<=p*best[0]
        count+=int(j>best[1])
        forced_total+=best[1]
        online_total+=j
        worst=max(worst,j-best[1])
    return dict(days=n,h=h,width=p,traces=total,subsets=total*len(possible),
                extra_charge=count,offline=forced_total,online=online_total,worst_excess=worst)

def named(args):
    """Compare first-coverage vetoes to independent enumeration.

    Each tick is unchanged, an unrelated change, an A advance or a B
    advance. Only events with full test follow-up create requests.
    An advance during the test of a request for that name blocks the
    release. The deadline gives up to two ticks of slack.
    """
    n,h=args
    last=n-h-1
    slots=range(last+1)
    all_sets=[cuts for i in range(last+2) for cuts in combinations(slots,i)]
    total=possible=serial_possible=0
    for seq in product(range(4),repeat=n):
        total+=1
        changes={i for i,c in enumerate(seq) if c}
        latest={a:min(a+2,last) for a in slots if seq[a]>=2}
        legal={a:{s for s in range(a,b+1) if seq[a] not in seq[s+1:s+h+1]}
               for a,b in latest.items()}
        best=[None,None]
        for cuts in all_sets:
            charge=delay=0
            for a,b in latest.items():
                first=next((v for v in cuts if v>=a),None)
                if first is None or first>b:
                    break
                if any(seq[v]==seq[a] for v in range(first+1,first+h+1)):
                    break
                charge+=any(seq[v] for v in range(first+1,first+h+1))
                delay+=first+h-a
            else:
                exc=sum(any(seq[s+1:s+h+1]) for s in cuts)
                val=(exc,charge,len(cuts),delay)
                if best[0] is None or val<best[0]:best[0]=val
                if all(y-x>=h for x,y in zip(cuts,cuts[1:])):
                    if best[1] is None or val<best[1]:best[1]=val
        for serial,expected in enumerate(best):
            result=oracle(changes,latest,h,serial=bool(serial),protect=True,permitted=legal)
            if result is None:
                assert expected is None
                continue
            stat=score(result,changes,latest,h,n-1)
            assert stat['missed']==0
            firsts=[next(s for s in result.cuts if s>=a) for a in latest]
            assert all(s in legal[a] for a,s in zip(latest,firsts))
            charged_count=sum(any(seq[s+1:s+h+1]) for s in firsts)
            assert (stat['exceptions'],charged_count,stat['promotions'],stat['delay'])==expected
        possible+=best[0] is not None
        serial_possible+=best[1] is not None
    return dict(days=n,h=h,traces=total,feasible=possible,serial_feasible=serial_possible,
                subsets=len(all_sets)*total)

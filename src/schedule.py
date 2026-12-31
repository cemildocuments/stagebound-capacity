"""Daily whole-snapshot validation with arrivals before promotion.

An arrival a must be served by a validation start in [a, latest[a]].
Work occupies [start, stop), so a slot released on day t is usable on t.
Currency is lost by any intervening change, including on promotion day.
No part of StageBound consults future events.
"""
from __future__ import annotations
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from typing import Iterable

@dataclass
class Run:
    cuts: list[int] = field(default_factory=list)
    attempts: list[tuple[int,int]] = field(default_factory=list)
    witnesses: list[int] = field(default_factory=list)

    @property
    def work(self) -> int:
        return sum(e-s for s,e in self.attempts)

    @property
    def peak(self) -> int:
        endpoints = [(s,1) for s,_ in self.attempts]+[(e,-1) for _,e in self.attempts]
        n = ans = 0
        for _,delta in sorted(endpoints):
            n += delta
            ans = max(n,ans)
        return ans

    @classmethod
    def finished(cls,cuts,h):
        return cls(list(cuts),[(s,s+h) for s in cuts])

def stream(events: Iterable[tuple[int,int|None]], h: int, allowed=None) -> Run:
    """Process ordered (change day, latest admissible cut or None) pairs.

    A background change can invalidate a trial without requiring a new one.
    A reserved trial can finish while a subsequent trial is under way.
    Input ends after observation through every admitted deadline. With
    a known calendar, a trial may be queued for a future opening. Events
    up to and including that opening simply update the pending batch.
    """
    if h < 1:
        raise ValueError('positive integer duration required')
    slots=sorted(allowed) if allowed is not None else None
    out=Run()
    trial=None
    previous=-1
    for q,limit in events:
        if q<=previous or (limit is not None and limit<q):
            raise ValueError('unordered dates or impossible deadline')
        previous=q
        k=bisect_left(slots,q) if slots is not None else None
        opening=q if slots is None else (slots[k] if k<len(slots) else None)
        if limit is not None and (opening is None or opening>limit):
            raise ValueError('no allowed cut within the arrival window')
        if trial is not None and q>trial:
            if q>trial+h:             # already completed without an intervening change
                out.cuts.append(trial)
                out.attempts.append((trial,trial+h))
                trial=None
            elif opening is not None and opening<=last:  # restart at next opening
                out.attempts.append((trial,q))
                trial=opening
            else:                     # the old trial is irrevocably reserved
                out.cuts.append(trial)
                out.attempts.append((trial,trial+h))
                out.witnesses.append(pivot)
                trial=None
        if limit is not None:
            if trial is None:
                trial=opening
                last,pivot=limit,q
            elif limit<last:
                last,pivot=limit,q
    if trial is not None:
        out.cuts.append(trial)
        out.attempts.append((trial,trial+h))
    return out

def stagebound(changes,latest,h,allowed=None):
    if not set(latest).issubset(changes):
        raise ValueError('every obligation must mark a change')
    return stream(((q,latest.get(q)) for q in sorted(changes)),h,allowed)

def changed_starts(changes,h):
    """All cuts invalidated before or on release, at integer day granularity."""
    return {s for q in changes for s in range(max(0,q-h),q)}

def certificate(changes, latest, h, allowed=None):
    """Reconstruct the forced intervals and a disjoint family independently."""
    bad=changed_starts(changes,h)
    impossible=[]
    forced=[]
    for a,end in sorted(latest.items(),key=lambda kv:(kv[1],kv[0])):
        starts=set(range(a,end+1))
        if allowed is not None:
            starts &= allowed
        if not starts:
            impossible.append(a)
        elif not starts.difference(bad):
            forced.append((a,max(starts),min(starts)))
    disjoint=[]
    right=-1
    for a,r,l in forced:
        if l>right:
            disjoint.append(a)
            right=r
    return impossible,[a for a,_,_ in forced],disjoint

def oracle(changes,latest,h,serial=False,allowed=None,protect=False,permitted=None):
    """Independent DAG optimum. Minimize exceptions, promotions, then delay.

    If protect is true, minimize requests first covered by a changed
    plan immediately after the primary exception count.
    A node is the last cut. Outgoing cuts must cover the next unserved
    arrival. A one-lane schedule also respects the preceding completion.
    For the requested-name veto, permitted[a] lists starts acceptable
    to a request at a when this is the first promotion through a.
    Arbitrary idle periods are allowed. Aborted tests cannot help an oracle.
    """
    arrivals=sorted(latest)
    if not arrivals:
        return Run()
    last=max(latest.values())
    bad=changed_starts(changes,h)
    prefix=[0]
    for x in arrivals:
        prefix.append(prefix[-1]+x)
    suffix=[last]*len(arrivals)
    for i in range(len(arrivals)-1,-1,-1):
        suffix[i]=min(suffix[i+1] if i+1<len(arrivals) else last,latest[arrivals[i]])
    seed=-h
    costs={seed:(0,0,0,0)}
    predecessor={}
    best=None
    for prev in range(seed,last+1):
        if prev not in costs:
            continue
        i=bisect_right(arrivals,prev)
        if i==len(arrivals):
            if best is None or costs[prev]<costs[best]:
                best=prev
            continue
        lo=max(arrivals[i],prev+h if serial else prev+1)
        for s in range(lo,suffix[i]+1):
            if allowed is not None and s not in allowed:
                continue
            j=bisect_right(arrivals,s)
            if permitted is not None and any(s not in permitted[a] for a in arrivals[i:j]):
                continue
            exc,r,m,lag=costs[prev]
            charge=int(s in bad)
            cost=(exc+charge,r+charge*(j-i)*int(protect),m+1,
                  lag+(s+h)*(j-i)-prefix[j]+prefix[i])
            if s not in costs or cost<costs[s]:
                costs[s]=cost
                predecessor[s]=prev
    if best is None:
        return None
    cuts=[]
    while best!=seed:
        cuts.append(best)
        best=predecessor[best]
    return Run.finished(cuts[::-1],h)

def single(changes,latest,h,end,mode):
    """One slot. Restart, guarded restart, immediate pin, or last-start batching.

    For the strict rule a missed deadline stays pending. Only work observed
    through end is counted. At completion, arrivals are considered first.
    """
    if mode not in ('restart','guarded','immediate','batch'):
        raise ValueError(mode)
    acts=set(changes)
    out=Run()
    waiting=[]
    trial=None
    for t in range(end+1):
        if t in latest:
            waiting.append(t)
        if not waiting:
            continue
        last=min(latest[a] for a in waiting)
        if trial is not None:
            if t in acts and (mode=='restart' or (mode=='guarded' and t<=last)):
                out.attempts.append((trial,t))
                trial=t
            elif t==trial+h:
                out.cuts.append(trial)
                out.attempts.append((trial,t))
                waiting=[a for a in waiting if a>trial]
                trial=None
                if not waiting:
                    continue
                last=min(latest[a] for a in waiting)
        if trial is None and (mode!='batch' or t>=last):
            trial=t
    if trial is not None and trial<end:
        out.attempts.append((trial,end))
    return out

def periodic(latest,h,end,period,phase):
    """A cut every period days if pending, skipping empty batches."""
    if period<h:
        raise ValueError('one-lane periodic benchmark requires period >= duration')
    starts=sorted({a+(phase-a)%period for a in latest})
    runs=Run.finished([s for s in starts if s+h<=end],h)
    runs.attempts.extend((s,end) for s in starts if s<end<s+h)
    return runs

def preferred(latest,h,end,phase):
    """One slot, next preferred promotion weekday or earlier deadline.

    A fixed-width window with at least h possible starts guarantees
    coverage even when a new request must wait for a running test.
    The chosen cut incorporates arrivals through its own day.
    """
    arrivals=sorted(latest)
    if len({b-a for a,b in latest.items()})>1 or any(b-a+1<h for a,b in latest.items()):
        raise ValueError('common window width of at least h required')
    cuts=[]
    i=0
    free=0
    while i<len(arrivals):
        a=arrivals[i]
        t=max(free,a)
        cut=min(latest[a],t+(phase-t-h)%7)
        assert cut>=t and cut+h<=end
        cuts.append(cut)
        free=cut+h
        i=bisect_right(arrivals,cut,lo=i)
    return Run.finished(cuts,h)

def score(out,changes,latest,h,end):
    """Unconditional deadline scores, with explicit censoring for latency."""
    cuts=out.cuts
    assert cuts==sorted(set(cuts)) and all(s+h<=end for s in cuts)
    lag=[]
    missed=0
    unserved=0
    for a,limit in sorted(latest.items()):
        i=bisect_left(cuts,a)
        if i>=len(cuts):
            unserved+=1
            missed+=1
        else:
            lag.append(cuts[i]+h-a)
            missed+=int(cuts[i]>limit)
    bad=changed_starts(changes,h)
    return dict(triggers=len(latest),missed=missed,censored=unserved,
                promotions=len(cuts),exceptions=len(bad.intersection(cuts)),
                attempts=len(out.attempts),work=out.work,peak=out.peak,
                delay=sum(lag),worst=max(lag,default=0))

def verify(out,changes,latest,h,allowed=None,extra_slots=0):
    """Verify the achieved objective, the witness bound, and slot use."""
    acts=set(changes)
    bad=changed_starts(acts,h)
    for a,r in latest.items():
        i=bisect_left(out.cuts,a)
        assert i<len(out.cuts) and out.cuts[i]<=r
    def opening_range(a):
        days=range(a,latest[a]+1)
        return days if allowed is None else [v for v in days if v in allowed]
    if allowed is not None:
        assert all(s in allowed for s,e in out.attempts)
    flags=[s for s in out.cuts if s in bad]
    assert len(out.witnesses)==len(flags)
    previous=-1
    for a,s in zip(out.witnesses,flags):
        opening=opening_range(a)
        assert previous<opening[0]<=s<=opening[-1]
        assert all(t in bad for t in opening)
        previous=opening[-1]
    if latest:
        width=min(len(opening_range(a)) for a in latest)
        assert out.peak<=1+(h-1+width-1)//width+extra_slots
    assert all(s<e<=s+h for s,e in out.attempts)
    assert all((s,s+h) in out.attempts for s in out.cuts)
    return True

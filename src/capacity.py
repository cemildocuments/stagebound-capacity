"""Capacity-controlled policies and an offline construction.

All methods see a tick's events before that tick's promotions. Limiting
the number of restarts in a batch does not change the number of slots.
"""
from bisect import bisect_left,bisect_right
from collections import deque
from .schedule import Run, changed_starts, score


def limits(h,p):
    if min(h,p)<1:
        raise ValueError("positive test length and window width required")
    return (h+p-1)//p, 1+(h+p-2)//p


def dispatch(events,h,cap,end,rule='full'):
    """Run a daily queue. events is an iterator of (tick,latest or None).
    The clock cannot see the next event. Completed reservations free capacity
    immediately. Waiting arrivals remain queued after a miss.
    """
    if rule not in ('full','once','pin','strict','early') or cap<1 or h<1:
        raise ValueError('invalid capacity, duration or restart rule')
    out=Run()
    busy=deque()
    pending=[]
    trial=None
    resets=0
    prior=-1
    def open_at(t):
        nonlocal trial,resets
        if pending and trial is None and len(busy)<cap:
            trial=t
            resets=0
    def promote(s):
        out.cuts.append(s)
        out.attempts.append((s,s+h))
    def through(t):
        nonlocal trial
        # Advance only through quiet days strictly before the event at t.
        while busy and busy[0]<=t:
            free=busy.popleft()
            if free<t:open_at(free)
        if trial is not None and trial+h<t:
            promote(trial)
            pending.clear()
            trial=None
    for t,right in events:
        if not prior<t<=end or (right is not None and right<t):
            raise ValueError('unordered events or invalid deadline')
        prior=t
        through(t)
        if trial is not None:
            last=min(pending)
            again=(rule=='strict' or (rule=='full' and t<=last)
                   or (rule=='early' and t<last)
                   or (rule=='once' and resets==0 and t<=last))
            if again:
                out.attempts.append((trial,t))
                resets+=1
                trial=t
            else:
                if trial+h<=end:
                    promote(trial)
                    if trial+h>t:busy.append(trial+h)
                elif trial<end:
                    out.attempts.append((trial,end))
                    busy.append(trial+h)
                pending.clear()
                trial=None
        if right is not None:pending.append(right)
        open_at(t)
    through(end+1)
    if trial is not None and trial<end:
        out.attempts.append((trial,end))
    return out


def backward(changes,latest,h,allowed=None):
    """Construct a minimum-approval hindsight schedule at the feasibility cap.

    Use the first quiet cut for each unforced request. For forced windows,
    take the rightmost left endpoint repeatedly, scanning backwards.
    """
    bad=changed_starts(changes,h)
    chosen=set()
    forced=[]
    for a,z in latest.items():
        starts=[s for s in range(a,z+1) if allowed is None or s in allowed]
        if not starts:raise ValueError('empty calendar window')
        quiet=next((s for s in starts if s not in bad),None)
        if quiet is None:forced.append((starts[0],starts[-1]))
        else:chosen.add(quiet)
    left=None
    for lo,hi in sorted(forced,reverse=True):
        if left is None or hi<left:
            left=lo
            chosen.add(lo)
    return Run.finished(sorted(chosen),h)


def arm(changes,latest,h,cap,end,rule='full'):
    return dispatch(((q,latest.get(q)) for q in sorted(changes)),h,cap,end,rule)


def guarded_by_batch(changes,latest,h,cap,end):
    """Independent extension of single-slot Guarded using a heap of free times.

    Batch recurrence for checking trajectories. It jumps to the first
    intervening event or completion. No promotion choice uses a later event.
    """
    from heapq import heapreplace
    days=sorted(changes)
    keys=sorted(latest)
    heap=[0]*cap
    i=0
    out=Run()
    while i<len(keys):
        trial=max(keys[i],heap[0])
        if trial>=end: break
        last=latest[keys[i]]
        j=i
        while True:
            while j<len(keys) and keys[j]<=trial:
                last=min(last,latest[keys[j]])
                j+=1
            k=bisect_right(days,trial)
            event=days[k] if k<len(days) else end+h+1
            if event>min(last,trial+h):break
            out.attempts.append((trial,event))
            trial=event
        if trial<end:out.attempts.append((trial,min(trial+h,end)))
        if trial+h<=end:out.cuts.append(trial)
        heapreplace(heap,trial+h)
        i=j
    return out


def assignments(run,changes,latest,h):
    bad=changed_starts(changes,h)
    for a in sorted(latest):
        j=bisect_left(run.cuts,a)
        if j<len(run.cuts):
            s=run.cuts[j]
            yield a,s,int(s in bad),s+h-a
        else:
            yield a,None,None,None


def metrics(run,changes,latest,h,end):
    m=score(run,changes,latest,h,end)
    m['charged']=sum(e or 0 for a,s,e,delay in assignments(run,changes,latest,h))
    return m


def audit_trial(run,changes,latest,h,end,cap):
    assert run.peak<=cap
    assert all(s<e<=min(end,s+h) for s,e in run.attempts)
    assert len({s for s,e in run.attempts})==len(run.attempts)
    attempts=set(run.attempts)
    assert all((s,s+h) in attempts for s in run.cuts)
    assert run.cuts==sorted(set(run.cuts))
    assert all(s<=end for s in changes)
    return True


def two_slot_min(changes,latest,h):
    """Exact number of approvals at two slots, or -1 if impossible.

    Vertex (u,v) stores the last two promoted cuts. A third must be no
    earlier than u+h, and has to serve the oldest uncovered request.
    Used for equal deadlines where two slots fall below the general bound.
    """
    if not latest:return 0
    arrivals=sorted(latest)
    assert len({v-a for a,v in latest.items()})==1
    bad=changed_starts(changes,h)
    finish=max(latest.values())
    # Both initial slots are free at zero. An absent start has time -h.
    dist={-h:{-h:0}}
    answer=len(arrivals)+1
    for v in range(-h,finish+1):
        if v not in dist:continue
        i=bisect_right(arrivals,v)
        if i==len(arrivals):
            answer=min(answer,min(dist[v].values()))
            continue
        a=arrivals[i]
        for u,cost in dist[v].items():
            for s in range(max(u+h,a),latest[a]+1):
                d=dist.setdefault(s,{})
                d[v]=min(d.get(v,answer),cost+int(s in bad))
    return answer if answer<=len(arrivals) else -1

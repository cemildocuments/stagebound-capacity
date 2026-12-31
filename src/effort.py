"""Work forced by histories that are indistinguishable before the next change."""
from bisect import bisect_right
from collections import Counter

def obligations(out,changes,latest,h,allowed=None):
    """Length of every tentative prefix and a lower bound on total work.

    Starts and quiet completions are mandatory for policies guaranteeing
    minimum exceptions on all continuations. Each reserved witness needs
    a full-length test in its window, finishing no earlier than the first
    moment the witness becomes forced. The fixed windows are disjoint.
    """
    dates=sorted(changes)
    lengths={}
    for s,e in out.attempts:
        i=bisect_right(dates,s)
        q=dates[i] if i<len(dates) else s+h+1
        lengths[s]=min(q-s,h)
        assert s+lengths[s]<=e<=s+h
    prefix=sum(lengths.values())
    quiet=0
    extra=0
    witnesses=iter(out.witnesses)
    prior=-1
    for s in out.cuts:
        i=bisect_right(dates,s)
        if i==len(dates) or dates[i]>s+h:
            quiet+=1
            continue
        q=dates[i]
        a=next(witnesses)
        eligible=[v for v in range(a,latest[a]+1) if allowed is None or v in allowed]
        assert prior<eligible[0]<=s<=eligible[-1]<q
        useful=max(lengths.get(v,0) for v in eligible if v+h>=q)
        assert useful>=lengths[s]
        extra+=h-useful
        prior=eligible[-1]
    assert next(witnesses,None) is None
    assert len(lengths)==len(out.attempts)
    assert prefix+extra<=out.work<=prefix+(h-1)*len(out.witnesses)
    assert quiet+len(out.witnesses)==len(out.cuts)
    load=Counter(t for start,stop in out.attempts for t in range(start,stop))
    assert max(load.values(),default=0)==out.peak and sum(load.values())==out.work
    return dict(starts=len(lengths),quiet=quiet,exceptions=len(out.witnesses),
                active_days=len(load),overlap_days=sum(x>1 for x in load.values()),
                additional_slot_days=out.work-len(load),
                prefix=prefix,completion=extra,lower=prefix+extra,actual=out.work,
                gap=out.work-prefix-extra)

def check_prefixes(out,changes,latest,h,allowed=None):
    """Create a continuation for each attempt, then remove that start.

    Compute a fresh optimum for the earlier arrivals on the altered history.
    Omitting the start must cost an extra exception or make coverage impossible.
    """
    from .schedule import oracle,changed_starts
    openings=set(range(max(latest.values(),default=-1)+1)) if allowed is None else set(allowed)
    acts=set(changes)
    required=quiet=impossible=more=0
    for s,e in out.attempts:
        received={a:v for a,v in latest.items() if a<=s}
        future={v+h for v in openings if s<v<=max(received.values())}
        altered={q for q in acts if q<=s}|future
        assert not any(s<q<=s+h for q in altered)
        invalid=changed_starts(altered,h)
        current=oracle(altered,received,h,allowed=openings)
        other=oracle(altered,received,h,allowed=openings-{s})
        assert current and s in current.cuts
        if other is None:
            impossible+=1
        else:
            assert len(invalid.intersection(other.cuts))>len(invalid.intersection(current.cuts))
            more+=1
        required+=1
        if not any(s<q<=s+h for q in acts):
            assert s in out.cuts
            quiet+=1
    assert quiet+len(out.witnesses)==len(out.cuts)
    return required,quiet,impossible,more

def batches(original, changes, latest, h):
    """Reconstruct the last trial and first subsequent change for each batch."""
    arrivals, dates = sorted(latest), sorted(changes)
    i = 0
    for s in original.cuts:
        j = bisect_right(arrivals, s, lo=i)
        a = min(arrivals[i:j], key=latest.get)
        i = j
        k = bisect_right(dates, s)
        q = dates[k] if k < len(dates) else s+h+1
        assert q > min(latest[a], s+h-1)
        yield a, latest[a], s, q
    assert i == len(arrivals)

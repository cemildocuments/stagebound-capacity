"""Advance notice for an individual StageBound trial on a daily calendar."""
from bisect import bisect_left, bisect_right
from .schedule import stream


def reviews(run, changes, latest, h):
    """Minimum prealerts to have an approver ready on every continuation.

    Each alert identifies a specific cut. Waiting until reservation is
    possible only when enough time remains between reservation and release.
    At a positive lead, validate the rule for every attempt by replaying
    the observed prefix with an additional change at completion.
    """
    dates = sorted(changes)
    events = [(q, latest.get(q)) for q in dates]
    arrivals = sorted(latest)
    trials = []
    for s, stop in run.attempts:
        i = bisect_left(run.cuts, s)
        promoted = i < len(run.cuts) and run.cuts[i] == s
        prev = run.cuts[i-1] if i else -1
        batch = arrivals[bisect_right(arrivals, prev):bisect_right(arrivals, s)]
        limit = min(latest[a] for a in batch)
        assert s <= limit
        k = bisect_right(dates, s)
        first = dates[k] if k < len(dates) else s+h+1
        exc = promoted and first <= s+h
        assert not exc or limit < first
        trials.append((s, stop, limit, first, promoted, exc))
    for lead in range(h+1):
        alerts = known = current = canceled = 0
        for s, stop, limit, first, promoted, exc in trials:
            t = s+h-lead
            if lead == 0:
                warn = exc
            else:
                warn = (promoted or stop > t) and limit < s+h
                # In this continuation the last change before the cutoff is
                # observed, then the next one arrives exactly at release.
                prefix = events[:bisect_right(dates, t)]
                alt = stream(prefix+[(s+h, None)], h)
                assert warn == (s in alt.cuts), (s, lead, limit, alt)
            assert not exc or warn
            if warn:
                alerts += 1
                known += int(exc and first <= t)
                canceled += int(not promoted)
                current += int(promoted and not exc)
        exceptions = len(run.witnesses)
        assert alerts == exceptions+current+canceled
        yield dict(lead=lead, alerts=alerts, confirmations=exceptions,
                   known=known, late_if_wait=exceptions-known,
                   current=current, canceled=canceled)


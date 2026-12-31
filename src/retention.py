"""An alternative contract allowing a completed test to await a decision.

The original tasks start, restart and finish as before. A completed task
uses no validation capacity while awaiting an approval. The alert is for
the original trial. It does not authorize releasing a different selection.
"""
from bisect import bisect_left
from .effort import batches


def retain(original, changes, latest, h, lead):
    """Return actual promotion dates and individual advance alerts by cut.

    At R, if the trial survives and R-s < lead, alert immediately.
    Otherwise alert when forced to reserve. Release current trials without
    delay. An exceptional release can wait for the reviewer, up to R+h.
    """
    if not 1 <= lead <= h:
        raise ValueError("lead must be from one tick through the test duration")
    alerts = {}
    release = {}
    previous = -1
    for a, r, s, q in batches(original, changes, latest, h):
        if r-s < lead:
            assert r < q and r < s+h
            alerts[s] = r
        finish = s+h
        if q <= s+h:
            assert s <= r < q
            alerts.setdefault(s, q)
            finish = max(finish, alerts[s]+lead)
            assert q <= finish <= r+h
        assert previous < finish
        release[s] = finish
        previous = finish
    return release, alerts


def evaluate(original, changes, latest, h, lead):
    release, alerts = retain(original, changes, latest, h, lead)
    delay = []
    waits = []
    for a, r in latest.items():
        s = original.cuts[bisect_left(original.cuts, a)]
        assert a <= s <= r and s+h <= release[s] <= r+h
        delay.append(release[s]-a)
        waits.append(release[s]-(s+h))
    held = [end-s-h for s, end in release.items() if end > s+h]
    exceptional = 0
    acts = set(changes)
    changed_while_held = 0
    for s, end in release.items():
        changed_while_held += int(any(t in acts for t in range(s+h+1, end+1)))
        if any(v in acts for v in range(s+1, end+1)):
            exceptional += 1
            assert s in alerts and s <= alerts[s] <= end-lead
        else:
            assert end == s+h
    assert exceptional == len(original.witnesses)
    return dict(hold_alerts=len(alerts), hold_exceptions=exceptional, held=len(held),
                held_ticks=sum(held), max_hold=max(held, default=0), hold_work=original.work,
                hold_delay=sum(delay), hold_worst=max(delay, default=0),
                held_requests=sum(w>0 for w in waits), held_request_ticks=sum(waits),
                changed_while_held=changed_while_held)


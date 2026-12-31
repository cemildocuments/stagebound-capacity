"""Last-start backup tests for cut-specific advance notice on a daily calendar."""
from .effort import obligations, batches
from .retention import evaluate
from .schedule import Run, changed_starts, score, verify


def standby(changes, latest, h, lead):
    """Process each change before that day's releases, alerts and starts.

    An alert identifies a single test by start day. An unused alert counts.
    At the latest start, back up only if the original cannot be announced
    then or no announcement is needed yet on a quiet continuation. Keep
    the earlier test if a change forces a decision with time to warn.
    """
    if h < 1 or not 0 <= lead <= h:
        raise ValueError("require 0 <= lead <= duration and positive duration")
    acts = set(changes)
    if not latest.keys() <= acts or any(a > b for a, b in latest.items()):
        raise ValueError("invalid daily request windows")
    out = Run()
    alerts = {}
    trial = backup = None
    for t in range(max(latest.values(), default=-h)+h+1):
        if trial is not None and t in acts:
            if t <= limit:
                # Restarts precede today's last-start decision.
                assert backup is None
                out.attempts.append((trial, t))
                trial = t
            else:
                assert limit < t <= trial+h
                cut = trial
                if backup is not None:
                    if t+lead <= trial+h:
                        out.attempts.append((backup, t))
                    else:
                        out.attempts.append((trial, t))
                        cut = backup
                out.cuts.append(cut)
                out.attempts.append((cut, cut+h))
                out.witnesses.append(pivot)
                alerts.setdefault(cut, t)
                assert alerts[cut] <= cut+h-lead
                trial = backup = None
        if trial is not None and t == trial+h:
            out.cuts.append(trial)
            out.attempts.append((trial, t))
            if backup is not None:
                out.attempts.append((backup, t))
            trial = backup = None
        if t in latest:
            if trial is None:
                trial = t
                pivot, limit = t, latest[t]
            elif latest[t] < limit:
                pivot, limit = t, latest[t]
        if lead and trial is not None and t == limit:
            d = limit-trial
            assert 0 <= d < h
            if d >= lead or t+lead > trial+h:
                backup = t
            if d < lead:
                alerts[trial if backup is None else backup] = t
    assert trial is None and backup is None
    out.attempts.sort()  # Report starts in chronological order, independently of cancellation order.
    return out, alerts


def lower_windows(original, changes, latest, h, lead):
    """Disjoint actual and counterfactual forced intervals for alert counts."""
    bad = changed_starts(changes, h)
    prior = -1
    for a, right, s, q in batches(original, changes, latest, h):
        if q > s+h and right-s >= lead:
            continue
        assert prior < a <= s <= right < s+h
        assert all(v in bad for v in range(a, s))
        if q <= s+h:
            assert all(v in bad for v in range(s, right+1))
        else:
            assert right+h-lead < s+h
            assert all(v < s+h <= v+h for v in range(s, right+1))
        yield a, right, s, int(q <= s+h)
        prior = right


def extra_tests(original, changes, latest, h, lead):
    """Necessary extra starts and incremental slot time under both guarantees.

    For a divergent change on completion, the limiting request cannot
    be covered by the original test without an earlier alert. If the
    last start is past that alert deadline, an urgent arrival exactly
    then would require the sole new alert to cover the urgent request.
    If the original could wait without alerting, the quiet continuation
    prohibits an alert. In both cases a later trial must run.
    """
    if not lead:
        return
    prior = -1
    for a, right, s, q in batches(original, changes, latest, h):
        if right >= s+h:
            continue
        quiet = right-s >= lead
        late = right > s+h-lead
        if not (quiet or late):
            continue
        assert prior < a <= s < right < min(q, s+h)
        forced_later = s+h-lead < q <= s+h
        # A later completion also pays the original completion term.
        # That term is at most h-(q-s), so charge only q-s extra ticks.
        cost = q-s if forced_later else min(q, s+h)-right
        assert 0 < cost <= h
        yield a, right, s, q, cost
        prior = right


def check(original, changes, latest, h, lead):
    """Verify alerts, the set of additional starts and the work bound."""
    out, alerts = standby(changes, latest, h, lead)
    verify(out, changes, latest, h, extra_slots=1)
    assert out.witnesses == original.witnesses
    assert len(out.cuts) == len(original.cuts)
    assert out.work >= original.work
    starts = {s for s, e in out.attempts}
    assert len(starts) == len(out.attempts)
    base = {s for s, e in original.attempts}
    assert base <= starts
    assert all(s in starts and s <= t <= s+h-lead for s, t in alerts.items())
    bad = changed_starts(changes, h)
    assert all(s in alerts for s in out.cuts if s in bad)
    windows = list(lower_windows(original, changes, latest, h, lead))
    keys = sorted(alerts)
    assert len(keys) == len(windows)
    for (a, r, s, forced), k in zip(windows, keys):
        assert a <= k <= r
        assert k in (r, s)
        if forced:
            assert k in out.cuts and k in bad
    assert sum(item[3] for item in windows) == len(out.witnesses)
    extras = list(extra_tests(original, changes, latest, h, lead))
    assert starts-base == {r for a, r, s, q, cost in extras}
    assert out.work >= sum(x[-1] for x in extras) + obligations(original, changes, latest, h)['lower']
    if all(r-a+1 >= h for a, r in latest.items()):
        assert out.peak <= 2
    return out, alerts, windows


def diagnostics(trace, original, changes, latest, h, certificates, work_rows):
    base = obligations(original, changes, latest, h)['lower']
    for lead in range(1, h+1):
        out, alerts, windows = check(original, changes, latest, h, lead)
        metrics = score(out, changes, latest, h, trace.size-1)
        held = evaluate(original, changes, latest, h, lead)
        assert held['hold_alerts'] == len(alerts) and held['hold_delay'] <= metrics['delay']
        assert not metrics['missed'] and metrics['exceptions'] == len(original.witnesses)
        for (a, r, s, forced), k in zip(windows, sorted(alerts)):
            certificates.append(dict(**trace.tags, lead=lead, arrival=str(trace.days[a]),
                last_start=str(trace.days[r]), original=str(trace.days[s]),
                original_finish=str(trace.days[s+h]), review_for=str(trace.days[k]),
                alerted=str(trace.days[alerts[k]]), latest_alert=str(trace.days[k+h-lead]),
                exceptional=forced, promoted=str(trace.days[(k if forced else s)+h])))
        extra = list(extra_tests(original, changes, latest, h, lead))
        work_lb = base + sum(x[-1] for x in extra)
        stops = dict(out.attempts)
        for a, r, s, q, cost in extra:
            stop = stops[r]
            work_rows.append(dict(**trace.tags, lead=lead, arrival=str(trace.days[a]),
                original=str(trace.days[s]), backup=str(trace.days[r]), slack=r-s,
                first_change=str(trace.days[q]) if q <= s+h else '',
                original_finish=str(trace.days[s+h]), backup_stop=str(trace.days[stop]),
                backup_promoted=int(r in out.cuts), extra_lower=cost, backup_work=stop-r))
        yield dict(**trace.tags, lead=lead, alerts=len(alerts), lower=len(windows),
                   unused=len(alerts)-metrics['exceptions'], extras=len(out.attempts)-len(original.attempts),
                   starts_lower=len(original.attempts)+len(extra), work_lower=work_lb,
                   work_gap=out.work-work_lb, **metrics, **held)


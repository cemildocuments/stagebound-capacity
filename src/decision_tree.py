"""Independent finite check of decisions made before later events are known.

Each policy must cover every request on every path of an event tree. At
a decision node an action is admissible only if every possible next event
still permits a solution. The costs returned for different leaves can be
attained by different policies. First minimize exceptions and advance
alerts separately. Then enforce both minima on every leaf and ask how few
starts and occupied ticks can be attained on each individual path.

Unlimited slots, one trial per start date. With identical information a
duplicate is dominated. Alerts can be postponed to the cutoff because
postponement never increases the number of calls. Starts unable to cover
any unresolved request can be dropped, as can redundant promotions.
"""
from functools import lru_cache
from itertools import product


def domains(n, h):
    """Unchanged, background, urgent, or a request with up to three ticks of slack."""
    last = n-1-h
    return [sorted({-2, -1, i, min(i+3, last)}) if i <= last else [-2, -1]
            for i in range(n)]


def solve(n, h, lead, targets=None):
    """Return two separate path minima in the lexicographic order of event histories.

    A bit at v denotes a test started at v. One mask keeps live tests, a
    second records which ones received timely notice. Last is the latest
    promoted start. Future actions are computed using only the prefix.
    """
    choices = domains(n, h)
    limits = {}
    if targets is not None:
        # Every continuation of a prefix must fit its own two budgets.
        for xs, (e, a) in zip(product(*choices), targets, strict=True):
            for t in range(n+1):
                key = xs[:t]
                left, right = limits.get(key, (n, n))
                limits[key] = min(left, e), min(right, a)

    @lru_cache(None)
    def transitions(xs, last, live, warned):
        t = len(xs)-1
        due = t-h
        pending = tuple(i for i in range(last+1, t+1) if xs[i] >= 0)
        # A release decision concerns only the trial completing now.
        releases = [(last, 0)]
        if due >= 0 and live & (1 << due):
            stale = int(any(v != -2 for v in xs[due+1:]))
            if (not stale or warned & (1 << due)) and any(i <= due for i in pending):
                releases.append((due, stale))
        result = []
        for after, exception in releases:
            todo = [i for i in pending if i > after]
            if any(xs[i] <= due for i in todo):
                continue
            # Any combination of still useful tests can continue. A new
            # one may start after the release decision at the same tick.
            possible = live | (1 << t)
            useful = 0
            windows = []
            for i in todo:
                mask = ((1 << (xs[i]+1))-1) & ~((1 << i)-1)
                useful |= mask
                if xs[i] <= t:
                    windows.append(mask)
            possible &= useful & ~((1 << max(0, due+1))-1)
            branch = possible
            while True:
                if all(branch & w for w in windows):
                    started = (branch >> t) & 1
                    active = branch.bit_count()
                    cutoff = t+lead-h
                    notify = 1 << cutoff if cutoff >= 0 else 0
                    flags = warned & branch
                    result.append((after, branch, flags, exception, 0, started, active))
                    if branch & notify:
                        result.append((after, branch, flags | notify, exception, 1, started, active))
                if not branch or targets is None:
                    # The first pass has free tests, so keep every useful trial.
                    break
                branch = (branch-1) & possible
        return result

    @lru_cache(None)
    def visit(history, last, live, warned, ne, na):
        if len(history) == n:
            return ((0, 0),) if not live else None
        leaves = []
        for event in choices[len(history)]:
            xs = history+(event,)
            best = None
            for prev, next_live, flags, e, a, starts, work in transitions(xs, last, live, warned):
                if targets is None:
                    x, y = e, a
                    count_e = count_a = 0
                else:
                    count_e, count_a = ne+e, na+a
                    if count_e > limits[xs][0] or count_a > limits[xs][1]:
                        continue
                    x, y = starts, work
                costs = visit(xs, prev, next_live, flags, count_e, count_a)
                if costs is None:
                    continue
                if best is None:
                    best = [(x+u, y+v) for u, v in costs]
                else:
                    best = [(min(i, x+u), min(j, y+v))
                            for (i,j), (u,v) in zip(best, costs, strict=True)]
            if best is None:
                return None
            leaves.extend(best)
        return tuple(leaves)

    value = visit((), -1, 0, 0, 0, 0)
    visit.cache_clear()
    transitions.cache_clear()
    return value


def validate(args):
    """Compare against the policies only after solving both games."""
    n, h, lead = args
    objectives = solve(n, h, lead)
    assert objectives is not None
    resources = solve(n, h, lead, objectives)
    assert resources is not None
    from .schedule import stagebound
    from .standby import standby, extra_tests
    from .effort import obligations
    extra_starts = extra_ticks = tight = attained = notices = 0
    for xs, (e,a), (starts,work) in zip(product(*domains(n,h)), objectives, resources, strict=True):
        acts = {t for t,v in enumerate(xs) if v != -2}
        latest = {t:v for t,v in enumerate(xs) if v >= 0}
        original = stagebound(acts, latest, h)
        out, alerts = standby(acts, latest, h, lead)
        minimum = obligations(original, acts, latest, h)['lower']
        extras = list(extra_tests(original, acts, latest, h, lead))
        lower = minimum + sum(v[-1] for v in extras)
        assert (len(out.witnesses), len(alerts)) == (e, a), (xs, h, lead, e, a)
        assert starts == len(original.attempts)+len(extras) == len(out.attempts), (xs, h, lead)
        assert lower <= work <= out.work, (xs, h, lead, lower, work, out.work)
        tight += work == lower
        attained += work == out.work
        extra_starts += len(extras)
        extra_ticks += lower-minimum
        notices += a
    return dict(ticks=n, h=h, lead=lead, histories=len(objectives), alerts=notices,
                necessary_starts=extra_starts, additional_lower=extra_ticks,
                work_bound_tight=tight, backup_work_optimal=attained)


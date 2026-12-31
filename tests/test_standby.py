import unittest
from itertools import product
from src.standby import check, standby, extra_tests
from src.schedule import stagebound, score


class StandbyTests(unittest.TestCase):
    def test_stale_trial_moves_to_backup(self):
        # The new trial on day 2 can be replaced through 4.
        # A change exactly at day 5 leaves one day to arrange approval.
        acts = [0, 2, 5]
        latest = {0: 4}
        base = stagebound(acts, latest, 3)
        alt, alerts, bounds = check(base, acts, latest, 3, 1)
        self.assertEqual(base.cuts, [2])
        self.assertEqual(alt.cuts, [4])
        self.assertEqual(alerts, {4: 5})
        self.assertEqual(bounds, [(0, 4, 2, 1)])
        self.assertEqual(alt.attempts, [(0, 2), (2, 5), (4, 7)])
        self.assertEqual(alt.peak, 2)

    def test_unused_review(self):
        acts = [0, 2]
        latest = {0: 4}
        base = stagebound(acts, latest, 3)
        for g in (1, 2, 3):
            alt, alerts, windows = check(base, acts, latest, 3, g)
            self.assertEqual(alt.cuts, [2])
            self.assertEqual(alerts, {} if g < 3 else {4: 4})
            self.assertEqual(len(windows), int(g == 3))

    def test_no_duplicate_on_last_start(self):
        alt, alerts = standby([0, 4], {0: 0}, 3, 1)
        self.assertEqual(alt.attempts, [(0, 3)])
        self.assertEqual(alerts, {0: 0})

    def test_prefix_consistency(self):
        # Enumerate prefixes without any access to results on later dates.
        for g in (1, 2, 3):
            seen = {}
            for xs in product(range(3), repeat=6):
                acts = {q for q, x in enumerate(xs) if x}
                latest = {q: q+2 for q, x in enumerate(xs) if x == 2}
                out, alerts = standby(acts, latest, 3, g)
                self.assertEqual(score(out, acts, latest, 3, 10)['missed'], 0)
                for t in range(6):
                    key = xs[:t+1]
                    state = (tuple((s, min(e, t+1)) for s, e in out.attempts if s <= t),
                             tuple(s for s in out.cuts if s+3 <= t),
                             tuple((s, q) for s, q in alerts.items() if q <= t))
                    self.assertEqual(seen.setdefault(key, state), state)

    def test_change_on_original_notice_deadline(self):
        acts, latest = [0, 3, 5], {0: 4}
        original = stagebound(acts, latest, 3)
        run, alerts, _ = check(original, acts, latest, 3, 1)
        self.assertEqual(alerts, {3: 5})
        self.assertEqual(run.cuts, [3])
        self.assertEqual(run.attempts, [(0, 3), (3, 6), (4, 5)])
        self.assertEqual(list(extra_tests(original, acts, latest, 3, 1)),
                         [(0, 4, 3, 5, 1)])

    def test_announce_original_at_last_start(self):
        acts, latest = [0, 3], {0: 4}
        original = stagebound(acts, latest, 3)
        for lead, cut, count in [(1, None, 3), (2, 3, 2), (3, 4, 3)]:
            run, alerts, _ = check(original, acts, latest, 3, lead)
            self.assertEqual(alerts, {} if cut is None else {cut: 4})
            self.assertEqual(len(run.attempts), count)
            self.assertEqual(run.cuts, [3])

    def test_change_past_original_cutoff(self):
        acts, latest = [0, 3, 6], {0: 4}
        original = stagebound(acts, latest, 3)
        for lead, cut in [(1, 4), (2, 3), (3, 4)]:
            run, alerts, windows = check(original, acts, latest, 3, lead)
            self.assertEqual(run.cuts, [cut])
            self.assertEqual(set(alerts), {cut})
            self.assertEqual(len(windows), 1)

    def test_must_leave_notice_for_urgent_arrival(self):
        acts, latest = [0, 3, 4, 5], {0: 4, 4: 4}
        original = stagebound(acts, latest, 3)
        run, alerts, _ = check(original, acts, latest, 3, 3)
        self.assertEqual(run.cuts, [4])
        self.assertEqual(alerts, {4: 4})

    def test_lead_bounds(self):
        with self.assertRaises(ValueError):
            standby([], {}, 2, 3)
        with self.assertRaises(ValueError):
            standby([0], {1: 3}, 2, 1)


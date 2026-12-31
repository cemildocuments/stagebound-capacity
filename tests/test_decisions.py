import unittest
from itertools import product
from src.decision_tree import solve, validate, domains
from src.schedule import stagebound
from src.standby import check, extra_tests
from src.retention import retain, evaluate


class AdvanceDecisionTests(unittest.TestCase):
    def test_hold_to_review(self):
        acts, latest = {0, 3, 6}, {0: 4}
        source = stagebound(acts, latest, 3)
        release, alerts = retain(source, acts, latest, 3, 1)
        self.assertEqual((release, alerts), ({3: 7}, {3: 6}))
        stats = evaluate(source, acts, latest, 3, 1)
        self.assertEqual(stats['held_ticks'], 1)
        self.assertEqual(stats['hold_work'], 6)

    def test_preserve_current_release(self):
        acts, latest = {0, 3, 7}, {0: 4}
        source = stagebound(acts, latest, 3)
        release, alerts = retain(source, acts, latest, 3, 1)
        self.assertEqual((release, alerts), ({3: 6}, {}))
        self.assertEqual(evaluate(source, acts, latest, 3, 1)['hold_alerts'], 0)

    def test_completion_overlap_not_double_counted(self):
        acts, latest = {1, 3}, {1: 2}
        source = stagebound(acts, latest, 3)
        alt, alerts, _ = check(source, acts, latest, 3, 3)
        self.assertEqual(alt.work, 5)
        self.assertEqual(alerts, {2: 2})
        self.assertEqual(list(extra_tests(source, acts, latest, 3, 3)),
                         [(1, 2, 1, 3, 2)])

    def test_branching(self):
        # The short and disrupted continuations agree through day 2.
        # The latter needs a review on day 3 and a second trial by day 2.
        choices = list(product(*domains(6, 3)))
        objectives = solve(6, 3, 1)
        adequate = solve(6, 3, 1, objectives)
        for tail, n, work in [(-2, 0, 4), (-1, 1, 6)]:
            i = choices.index((2, -2, -2, tail, -2, -2))
            self.assertEqual(objectives[i], (n, n))
            self.assertEqual(adequate[i], (2, work))
        self.assertIsNone(solve(6, 3, 1, [(0,0)]*len(choices)))

    def test_short_games(self):
        for h in range(1, 5):
            for g in range(1, h+1):
                result = validate((5, h, g))
                self.assertGreater(result['histories'], 0)
                self.assertLessEqual(result['work_bound_tight'], result['histories'])

    def test_retention_is_causal(self):
        for g in (1, 2, 3):
            seen = {}
            for xs in product(range(3), repeat=6):
                acts = {q for q, x in enumerate(xs) if x}
                latest = {q: q+2 for q, x in enumerate(xs) if x == 2}
                original = stagebound(acts, latest, 3)
                release, alerts = retain(original, acts, latest, 3, g)
                for t in range(6):
                    state = tuple((s, q) for s, q in release.items() if q <= t), tuple(
                             (s, q) for s, q in alerts.items() if q <= t)
                    self.assertEqual(seen.setdefault(xs[:t+1], state), state)


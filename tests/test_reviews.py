"""Check early alerts by explicit future changes on short daily traces."""
import unittest
from itertools import product
from src.schedule import stagebound, changed_starts
from src.reviews import reviews


class TestReviews(unittest.TestCase):
    def test_canceled_at_alert_time(self):
        c = {0, 2, 4}
        latest = {0: 4}
        out = stagebound(c, latest, 3)
        # The day-2 trial is canceled exactly at the one-day cutoff.
        table = list(reviews(out, c, latest, 3))
        self.assertEqual([r['alerts'] for r in table], [0, 1, 2, 2])
        self.assertEqual(table[2]['canceled'], 1)

    def test_already_committed(self):
        c = {0, 1}
        out = stagebound(c, {0: 0}, 3)
        table = list(reviews(out, c, {0: 0}, 3))
        self.assertEqual([r['known'] for r in table], [1, 1, 1, 0])
        self.assertTrue(all(r['alerts'] == 1 for r in table))

    def test_every_short_continuation(self):
        for h in range(1, 4):
            for xs in product(range(4), repeat=4):
                # 0 silent, 1 background, 2 urgent, 3 flexible
                changes = {t for t, x in enumerate(xs) if x}
                latest = {t: t+2*(x-2) for t, x in enumerate(xs) if x > 1}
                out = stagebound(changes, latest, h)
                table = list(reviews(out, changes, latest, h))
                for lead in range(1, h+1):
                    required = 0
                    for s, stop in out.attempts:
                        t = s+h-lead
                        past = {q for q in changes if q <= t}
                        received = {q: r for q, r in latest.items() if q <= t}
                        for nxt in product((0, 1), repeat=lead):
                            case = past | {t+j+1 for j, x in enumerate(nxt) if x}
                            other = stagebound(case, received, h)
                            if s in other.cuts and s in changed_starts(case, h):
                                required += 1
                                break
                    self.assertEqual(required, table[lead]['alerts'])


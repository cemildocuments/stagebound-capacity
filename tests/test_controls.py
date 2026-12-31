"""Regression checks for admission evidence and the matched calendar comparison."""
from datetime import datetime, timedelta
import unittest

from src.panel import Trace, notice_flags
from src.variants import openings
from src.retention import evaluate
from src.schedule import stagebound


def half_days(q):
    # One request at tick 2. The only quiet start in [2,10] is q.
    times=[datetime(2025, 1, 1)+timedelta(hours=12*t) for t in range(19)]
    events={2:{'trigger':['a']}, q:{'trigger':[]}, q+7:{'trigger':[]}}
    return Trace('focal','server','apt','twice',times,events,[],{},[])


class AdmissionTests(unittest.TestCase):
    def test_separate_notices_do_not_combine(self):
        hits=[('n1','2024-12-20',False,True,''),
              ('n2','2024-12-30',True,False,'')]
        flags=notice_flags(hits,'2025-01-01')
        self.assertTrue(flags['prior'] and flags['listed'])
        self.assertFalse(flags['listed_cve'] or flags['listed_prior'])

    def test_same_date_is_not_prior(self):
        hits=[('n','2025-01-01',True,True,'2024-12-15')]
        today=notice_flags(hits,datetime(2025,1,1,12))
        self.assertTrue(today['listed_cve'])
        self.assertFalse(today['listed_prior'] or today['kev_prior'])
        tomorrow=notice_flags(hits,datetime(2025,1,2))
        self.assertTrue(tomorrow['listed_prior'] and tomorrow['kev_prior'])

    def test_no_evidence(self):
        self.assertFalse(any(notice_flags([], '2025-01-01').values()))


class RetentionTests(unittest.TestCase):
    def test_new_change_during_review(self):
        changes = {0, 2, 5, 6}
        latest = {0:4, 2:6}
        original = stagebound(changes,latest,3)
        result = evaluate(original,changes,latest,3,1)
        self.assertEqual((result['held'],result['held_ticks']),(1,1))
        self.assertEqual((result['held_requests'],result['held_request_ticks']),(2,2))
        self.assertEqual(result['changed_while_held'],1)

    def test_change_at_completion_only(self):
        changes = {0, 2, 5}
        latest = {0:4, 2:6}
        original = stagebound(changes,latest,3)
        result = evaluate(original,changes,latest,3,1)
        self.assertEqual(result['held'],1)
        self.assertEqual(result['changed_while_held'],0)


class OpeningTests(unittest.TestCase):
    def test_only_midnight_quiet(self):
        rows=list(openings(half_days(8)))
        self.assertEqual([r['exceptions'] for r in rows],[0,0,1])
        self.assertEqual([r['additional_forced'] for r in rows],[0,0,1])

    def test_only_noon_quiet(self):
        rows=list(openings(half_days(7)))
        self.assertEqual([r['exceptions'] for r in rows],[0,1,0])
        self.assertEqual([r['additional_forced'] for r in rows],[0,1,0])
        self.assertEqual({(r['triggers'],r['changes']) for r in rows},{(1,3)})

    def test_admission_boundary_retains_later_changes(self):
        tr=half_days(8)
        tr.changes[15]['trigger']=['b']
        for row in openings(tr):
            self.assertEqual((row['triggers'],row['changes']),(1,3))


if __name__=='__main__':
    unittest.main()

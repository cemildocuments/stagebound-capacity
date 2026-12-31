import unittest
from itertools import product
from src.effort import obligations, check_prefixes
from src.schedule import periodic,stagebound,score,preferred,oracle

class WorkTests(unittest.TestCase):
    def test_changed_on_release(self):
        acts={0,3,6}
        latest={0:4,3:7}
        run=stagebound(acts,latest,3)
        self.assertEqual(run.attempts,[(0,3),(3,6)])
        self.assertEqual(run.cuts,[3])
        w=obligations(run,acts,latest,3)
        self.assertEqual((w['prefix'],w['gap'],w['exceptions']),(6,0,1))
        self.assertEqual(check_prefixes(run,acts,latest,3)[:2],(2,0))

    def test_extra_work_can_be_positive(self):
        # At 3 a second change forces the trial from 2 to finish at 5.
        acts={0,2,3}
        latest={0:2}
        out=stagebound(acts,latest,3)
        self.assertEqual(out.attempts,[(0,2),(2,5)])
        w=obligations(out,acts,latest,3)
        self.assertEqual((w['prefix'],w['completion'],w['lower'],w['actual']),(3,1,4,5))

    def test_queued_calendar(self):
        acts={2,3,4,5,7,9,10,11,12}
        latest={2:10,3:6,4:9,7:13,11:14}
        opening={4,6,8,9,11,14}
        out=stagebound(acts,latest,3,opening)
        w=obligations(out,acts,latest,3,opening)
        self.assertEqual(out.witnesses[0],3)
        self.assertEqual(w['starts'],check_prefixes(out,acts,latest,3,opening)[0])
        self.assertEqual(w['quiet']+w['exceptions'],len(out.cuts))
        self.assertLessEqual(w['lower'],w['actual'])

    def test_zero_conflict(self):
        for h,p in product(range(1,6),range(1,8)):
            acts={0,14,28}
            latest={t:t+p-1 for t in acts}
            out=stagebound(acts,latest,h)
            w=obligations(out,acts,latest,h)
            self.assertEqual(w['actual'],3*h)
            self.assertEqual(w['lower'],w['actual'])
            self.assertEqual(check_prefixes(out,acts,latest,h)[:2],(3,3))

    def test_preferred_weekday(self):
        latest={a:a+4 for a in [1,2,3,5,6,8,9]}
        first=preferred(latest,3,16,0)
        self.assertEqual(first.cuts,[4,9])
        for phase in range(7):
            run=preferred(latest,3,16,phase)
            self.assertEqual(score(run,set(latest),latest,3,16)['missed'],0)
            self.assertEqual(run.peak,1)
        with self.assertRaises(ValueError):
            preferred({1:3,2:6},3,10,0)

    def test_requested_name_conflict(self):
        # Short future requires zero exceptions, long future requires
        # approval of cut 0 to avoid a same-name change during testing.
        for h,p in product(range(1,8),range(2,10)):
            short={0,1}
            later=set(range(h+1,max(h+1,p)+1))
            long=short|later
            req={a:a+p-1 for a in {0}|later}
            legal={a:{s for s in range(a,v+1) if not any(s<t<=s+h for t in req)}
                   for a,v in req.items()}
            self.assertEqual(legal[0],{0})
            a=oracle(short,{0:p-1},h)
            b=oracle(long,req,h,permitted=legal)
            self.assertEqual(score(a,short,{0:p-1},h,p+h)['exceptions'],0)
            self.assertNotIn(0,a.cuts)
            self.assertEqual(score(b,long,req,h,max(req.values())+h)['exceptions'],1)
            self.assertEqual(b.cuts[0],0)
            self.assertIsNone(oracle(long,req,h,permitted=legal,allowed=set(range(1,max(req.values())+1))))

    def test_truncated_periodic_work(self):
        latest={0:4,8:12}
        out=periodic(latest,3,16,7,0)
        self.assertEqual(out.cuts,[0])
        self.assertEqual(out.attempts,[(0,3),(14,16)])
        sc=score(out,set(latest),latest,3,16)
        self.assertEqual((sc['work'],sc['censored'],sc['missed']),(5,1,1))

if __name__=='__main__':
    unittest.main()

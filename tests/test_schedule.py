import itertools
import unittest
from src.schedule import (stagebound, stream, changed_starts, certificate, verify, oracle,
                          single, score, periodic)

class ScheduleTests(unittest.TestCase):
    def test_no_obligations(self):
        self.assertEqual(stagebound([1,4],{},3).cuts,[])
        self.assertEqual(oracle([],{},3).cuts,[])

    def test_release_day_tie(self):
        run=stagebound([0,3],{0:1,3:5},3)
        self.assertEqual(run.cuts,[0,3])
        self.assertEqual(run.witnesses,[0])
        self.assertEqual(run.peak,1)
        self.assertTrue(verify(run,[0,3],{0:1,3:5},3))

    def test_last_legal_restart(self):
        run=stagebound([1,3],{1:3,3:6},3)
        self.assertEqual(run.cuts,[3])
        self.assertEqual(run.work,5)
        self.assertEqual(run.attempts,[(1,3),(3,6)])

    def test_unrelated_change(self):
        run=stagebound([0,1,2,3],{0:2},3)
        self.assertEqual(run.cuts,[2])
        self.assertEqual(run.witnesses,[0])
        self.assertEqual(run.work,5)

    def test_nonmonotone_deadlines(self):
        run=stagebound([0,2,3,4],{0:7,2:3,4:9},4)
        self.assertEqual(run.cuts,[3,4])
        self.assertEqual(run.witnesses,[2])

    def test_abort_at_completion(self):
        run=stagebound([0,3],{0:3,3:7},3)
        self.assertEqual(run.cuts,[3])
        self.assertEqual(run.work,6)
        self.assertEqual(run.peak,1)

    def test_missed_when_no_finish_by_end(self):
        r=single([0,1,2,3],{0:1},2,3,'restart')
        self.assertEqual(r.cuts,[])
        self.assertEqual(score(r,[0,1,2,3],{0:1},2,3)['censored'],1)

    def test_single_lane_separation(self):
        for h in range(2,8):
            for w in range(h-1,14):
                j=w+1
                tail=list(range(j+h+1,j+max(w,h)+2))
                acts=list(range(j+1))+tail
                limits={a:a+w for a in acts}
                end=acts[-1]+w+h
                exp=stagebound(acts,limits,h)
                self.assertEqual(exp.peak,2)
                self.assertEqual(len(exp.witnesses),1)
                off=oracle(acts,limits,h,serial=True)
                self.assertEqual(score(off,acts,limits,h,end)['exceptions'],1)
                on=single(acts,limits,h,end,'guarded')
                stats=score(on,acts,limits,h,end)
                self.assertEqual(stats['missed'],0)
                self.assertGreaterEqual(stats['exceptions'],2)

    def test_peak_bound_is_attained(self):
        for h,w in itertools.product(range(1,9),range(9)):
            acts=list(range(70))
            limits={t:t+w for t in acts}
            out=stagebound(acts,limits,h)
            self.assertEqual(out.peak,1+(h-1+w)//(w+1))
            verify(out,acts,limits,h)

    def test_calendar(self):
        imp,forced,lb=certificate([2,3,4,6],{2:3,4:5,6:8},2,{3,7})
        self.assertEqual((imp,forced,lb),([4],[2],[2]))
        self.assertIsNone(oracle([2,4],{2:3,4:5},2,allowed={3,7}))
        self.assertEqual(periodic({1:4,3:6,6:9},2,10,4,1).cuts,[1,5])

    def test_bad_input(self):
        with self.assertRaises(ValueError):stagebound([],{1:3},2)
        with self.assertRaises(ValueError):stream([(3,4),(2,5)],1)
        with self.assertRaises(ValueError):stream([(3,2)],1)
        with self.assertRaises(ValueError):stream([],0)
        with self.assertRaises(ValueError):periodic({},4,10,3,1)

    def test_sharp_lower_bound_pair(self):
        for h,p in itertools.product(range(2,11),range(1,12)):
            k=(h-2)//p+1
            t=k*p
            old=list(range(p-1,t,p))
            self.assertTrue(all(s<t<s+h for s in old))
            tail=list(range(t+h+1,max(t+h+1,t+p)+1))
            a=list(range(t+p))
            b=list(range(t+1))+tail
            for acts in (a,b):
                latest={s:s+p-1 for s in acts}
                opt=oracle(acts,latest,h)
                self.assertEqual(score(opt,acts,latest,h,acts[-1]+p+h)['exceptions'],k)
                sb=stagebound(acts,latest,h)
                verify(sb,acts,latest,h)
                self.assertEqual(sb.peak,k+1)
                self.assertEqual(sb.cuts[:k],old)
                if acts==b:
                    self.assertIn(t,opt.cuts)
                else:
                    self.assertEqual(opt.cuts[:k],old)

    def test_request_lower_bound(self):
        for h,p in itertools.product(range(1,9),range(2,13)):
            requests={s:s+p-1 for s in range(p)}
            base=list(range(p+1))
            alt=base+list(range(p+h,max(p+h,2*p-1)+1))
            for acts,count in [(base,1),(alt,p)]:
                chosen=stagebound(acts,requests,h)
                self.assertEqual(chosen.cuts,[p-1])
                better=oracle(acts,requests,h,protect=True)
                bad=changed_starts(acts,h)
                self.assertEqual(sum(s in bad for s in better.cuts),1)
                self.assertEqual(sum(next(s for s in better.cuts if s>=a) in bad for a in requests),count)
            if p>h:
                for acts,count in [(base,1),(alt,p)]:
                    daily={i:i+p-1 for i in acts}
                    better=oracle(acts,daily,h,protect=True)
                    self.assertEqual(stagebound(acts,daily,h).cuts[0],p-1)
                    stale=changed_starts(acts,h)
                    self.assertEqual(sum(s in stale for s in better.cuts),1)
                    self.assertEqual(sum(next(s for s in better.cuts if s>=a) in stale for a in daily),count)

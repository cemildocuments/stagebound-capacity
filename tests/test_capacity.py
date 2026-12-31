import unittest
from itertools import product,combinations
from random import Random
from src.capacity import (limits,dispatch,arm,backward,assignments,guarded_by_batch,
                          two_slot_min)
from src.schedule import single,stagebound,score,certificate
from src.pool import Pool,History,replay,check_pool
from src.promises import certify,optimum
from src.stress import lane,indistinguishable,contested
from src.comparisons import scenarios,notice_histories

def history(requests,h,p,end,changes=(),name='a'):
    return History(name,0,end,set(requests)|set(changes),{t:t+p-1 for t in requests})

class Threshold(unittest.TestCase):
    def test_slot_bounds(self):
        for h,p in product(range(1,12),repeat=2):
            m,k=limits(h,p)
            self.assertIn(k-m,(0,1))
            self.assertTrue((m-1)*p<h<=m*p and (k-2)*p<h-1<=(k-1)*p)
        self.assertEqual(limits(3,5),(1,2))
        self.assertEqual(limits(5,2),(3,3))

    def test_both_slots_initially_available(self):
        self.assertEqual(two_slot_min({0,1},{0:0,1:1},5),1)
        self.assertEqual(two_slot_min({0,1,2},{0:0,1:1,2:2},5),-1)

    def test_empty_calendar(self):
        with self.assertRaises(ValueError):backward({1},{1:2},1,{0,3})
        self.assertEqual(backward(set(),{},1,set()).work,0)

    def test_heterogeneous_calendar(self):
        ch={1,3,4,6,7,9,11,12}
        v={1:5,3:8,6:10,9:13}
        slots={2,4,5,7,9,10,12}
        r=backward(ch,v,4,slots)
        self.assertLessEqual(r.peak,2)
        self.assertEqual(len(certificate(ch,v,4,slots)[2]),score(r,ch,v,4,17)['exceptions'])

    def test_duplicate_events(self):
        with self.assertRaises(ValueError):dispatch([(0,2),(0,3)],1,2,4)
        with self.assertRaises(ValueError):dispatch([],1,0,2)
        with self.assertRaises(ValueError):dispatch([(3,1)],1,2,4)

    def test_guarded_equivalence(self):
        x={0,1,4,5,8}
        v={t:t+4 for t in x}
        for cap in (1,2):
            r=arm(x,v,3,cap,15)
            self.assertEqual(r,guarded_by_batch(x,v,3,cap,15))
            if cap==1:self.assertEqual(r,single(x,v,3,15,'guarded'))
            else:self.assertEqual(r.cuts,stagebound(x,v,3).cuts)
        self.assertEqual(arm(x,v,3,1,15).attempts,[(0,1),(1,4),(4,7),(7,8),(8,11)])
        self.assertEqual(arm(x,v,3,2,15).attempts,[(0,1),(1,4),(4,7),(5,8),(8,11)])
        self.assertEqual([arm(x,v,3,c,15).work for c in (1,2)],[11,13])

    def test_full_prefix(self):
        self.assertEqual(len(list(indistinguishable())),48)

    def test_cohorts(self):
        a=list(scenarios())
        self.assertEqual(len(a),102)
        self.assertEqual(sum(d>=2*h-1 for _,h,d,t in a),74)
        _,_,rows=notice_histories('advisories')
        self.assertEqual(sum(x['full'] for x in rows),3649)

class Borrowing(unittest.TestCase):
    def test_guards_on_input(self):
        for v in [dict(p=1),dict(p=2,budget=-1),dict(p=2,mode='eager',recycle=True),
                  dict(p=2,reserve=-1)]:
            with self.assertRaises(ValueError):Pool(['a'],2,**v)

    def test_no_lender_after_last_tick(self):
        qs=[history([0,1,2],2,2,6),History('b',0,2,set(),{})]
        p=replay(qs,2,2)
        self.assertEqual(p.days[2],(1,1,1,0,1))
        self.assertEqual(check_pool(p,qs,2)[0]['bill'],0)

    def test_one_tick_transfer_at_equal_total_work(self):
        qs=[history([0,1,2],2,2,6,[5]),History('b',0,6,set(),{})]
        p=replay(qs,2,2,budget=1,recycle=True)
        stats,loans,effects=check_pool(p,qs,2)
        self.assertEqual(loans,[('a',2,3,'transfer')])
        self.assertEqual(stats['avoided'],1)
        self.assertEqual((stats['work_delta'],stats['attempt_delta'],p.high),(0,0,1))
        self.assertEqual(effects,[('a',2,3,2,1,0)])

    def test_recall_cost(self):
        qs=[history([0,2,3],3,3,10),history([4],3,3,10,name='b')]
        p=replay(qs,3,3)
        stats,loans,_=check_pool(p,qs,3)
        self.assertIn(('a',3,4,'recall'),loans)
        self.assertEqual(stats['work_delta'],1)

    def test_zero_budget(self):
        qs=[history([0,1,2,5],2,2,10),History('b',0,10,set(),{})]
        for recycle in (True,False):
            p=replay(qs,2,2,budget=0,recycle=recycle)
            self.assertEqual(p.lanes['a'].run,p.lanes['a'].baseline)

    def test_eager_harms(self):
        for seq,metric in [([0,3,5,9,10],'slower'),([0,3,5,9,12,14],'new_charged')]:
            qs=[history(seq,3,5,23),History('b',0,23,set(),{})]
            g=check_pool(replay(qs,3,5),qs,3)[0]
            e=check_pool(replay(qs,3,5,'eager'),qs,3)[0]
            self.assertEqual(g[metric],0)
            self.assertGreater(e[metric],0)

    def test_scarce_pool(self):
        self.assertEqual(len(list(contested())),84)

    def test_compare_every_two_queue_cut_set(self):
        # Form all admissible schedules directly. Do not require one cut per
        # virtual batch, impose a capacity threshold, or use interval packing.
        h=p=2
        words=list(product(range(3),repeat=4))
        def build(name,word):
            q=lane(name,word,h,p)
            b=single(q.changes,q.latest,h,q.end,'guarded')
            limits={a:(v,x) for a,v,x,_ in assignments(b,q.changes,q.latest,h)}
            values=[]
            cuts=range(len(word)+p-1)
            for length in range(len(cuts)+1):
                for seq in combinations(cuts,length):
                    flags={s:any(s<t<=s+h for t in q.changes) for s in seq}
                    for a,(v,x) in limits.items():
                        f=next((s for s in seq if a<=s<=v),None)
                        if f is None or flags[f]>x:break
                    else:
                        load=tuple(sum(s<=i<s+h for s in seq) for i in range(q.end))
                        values.append((sum(flags.values()),load))
            return q,b,values
        aa=[build('a',w) for w in words]
        bb=[build('b',w) for w in words]
        for (a,ga,x),(b,gb,y) in product(aa,bb):
            base={'a':ga,'b':gb}
            expected=min(v+w for v,l in x for w,m in y
                         if all(q+r<=2 for q,r in zip(l,m)))
            info,cuts=certify([a,b],base,2,[2]*a.end+[0])
            self.assertEqual(expected,info['fleet_min'])
            out=check_pool(replay([a,b],h,p,reserve=2),[a,b],h,base)[0]
            self.assertEqual((out['exceptions'],out['charged']),
                             (info['full_min'],info['full_charged_min']))

    def test_capacity_search_general_choices(self):
        # Random lists with arbitrary costs test the search independently
        # of their origin in the scheduling problem.
        rng=Random(713)
        for _ in range(200):
            h=rng.randint(1,4)
            n=rng.randint(1,6)
            slots=[rng.randint(1,n) for _ in range(8+h)]
            groups={j:{s:rng.randrange(2) for s in rng.sample(range(9),rng.randint(1,4))}
                    for j in range(n)}
            candidates=[sum(groups[j][v] for j,v in enumerate(c))
                        for c in product(*groups.values())
                        if all(sum(v<=t<v+h for v in c)<=limit for t,limit in enumerate(slots))]
            if candidates:self.assertEqual(optimum(groups,h,slots)[0],min(candidates))

class Timing(unittest.TestCase):
    def test_common_cost(self):
        from src.timing import timing_case
        for h in range(3,16):
            # The only change occurs exactly at the late test's finish.
            r=timing_case(h,1<<(2*h-3))
            self.assertEqual([r[k+'_exceptions'] for k in ('fixed','late','shield')],[2,2,1])
            for k in ('fixed','late','shield'):
                self.assertEqual((r[k+'_attempts'],r[k+'_work'],r[k+'_fleet_peak']),(h+2,4*h-1,2))

    def test_loan_lost_at_transfer(self):
        from src.timing import timing_case
        for h in range(2,12):
            r=timing_case(h,1<<(h-2))
            self.assertFalse(r['uninterrupted'])
            self.assertEqual(r['fixed_exceptions'],r['shield_exceptions'])
            self.assertEqual(r['shield_work']-r['fixed_work'],h-1)
            self.assertEqual(r['shield_start'],r['fixed_start'])

if __name__=='__main__':unittest.main()

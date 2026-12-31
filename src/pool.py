"""Online use of otherwise idle validation slots.

There is one virtual queue per active template and one shared physical pool.
A loan is speculative and can be canceled at a tick boundary. A transferred
trial stays on its physical slot. Slot labels can be reassigned.
"""
from __future__ import annotations
from dataclasses import dataclass,field
from collections import Counter
from .schedule import Run,single,changed_starts
from .capacity import assignments,metrics,audit_trial


@dataclass
class History:
    name:str
    start:int
    end:int
    changes:set
    latest:dict


@dataclass
class Lane:
    key:str
    pending:list=field(default_factory=list)
    clock:int|None=None
    locked:bool=False
    physical:int|None=None
    spare:int|None=None
    run:Run=field(default_factory=Run)
    baseline:Run=field(default_factory=Run)
    loans:list=field(default_factory=list)
    first:int|None=None

    def cancel(self,t,why):
        if self.spare is not None:
            self.run.attempts.append((self.spare,t))
            self.loans.append((self.spare,t,why))
            self.spare=None

    def advance(self,t,change,limit,h,shadow):
        """Apply current events, finish mandatory work and offer loans.
        No access to future changes, history length, or future budgets.
        """
        if change:
            self.cancel(t,'change')
            if self.clock is not None and not self.locked:
                if t<=self.pending[0][1]:
                    self.baseline.attempts.append((self.clock,t))
                    if self.physical is not None:
                        self.run.attempts.append((self.physical,t))
                    self.physical=self.clock=None
                else:
                    self.locked=True
        if self.physical is not None and self.physical+h==t:
            self.run.cuts.append(self.physical)
            self.run.attempts.append((self.physical,t))
            self.physical=None
        if self.clock is not None and self.clock+h==t:
            self.baseline.cuts.append(self.clock)
            self.baseline.attempts.append((self.clock,t))
            self.pending=[r for r in self.pending if r[0]>self.clock]
            self.clock=None
            self.locked=False
            self.first=None
            assert self.physical is None
        if limit is not None:
            assert change
            self.pending.append((t,limit))
            if self.locked and self.first is None:self.first=t
        if self.clock is None and self.pending:
            self.clock=t
            last=self.run.cuts[-1] if self.run.cuts else -1
            if self.pending[-1][0]>last:
                if self.spare is not None:
                    self.loans.append((self.spare,t,'transfer'))
                    assert self.pending[-1][0]<=self.spare<t<self.spare+h
                    self.physical=self.spare
                    if not shadow:self.clock=self.spare
                    self.spare=None
                else:self.physical=t
            else:assert shadow and self.spare is None
        if self.spare is not None:assert self.first is not None
        if self.first is not None:assert self.locked and self.first>self.clock


class Pool:
    """Tick interface. The common width p and duration h satisfy p >= h.
    'shield' preserves virtual decisions. 'eager' recomputes at transfer.
    'reverse' reverses the static tie order but retains oldest-request priority.
    'latest' gives younger blocked groups priority. 'fixed' forbids loans.
    """
    def __init__(self,keys,h,p,mode='shield',budget=None,reverse=False,latest=False,recycle=False,
                 late=False,critical=False,reserve=0):
        if not (1<=h<=p) or mode not in ('shield','eager','fixed'):
            raise ValueError('expected daily p >= h >= 1 and a valid mode')
        if budget is not None and (type(budget)!=int or budget<0):
            raise ValueError('budget must count nonnegative slot-ticks')
        if type(reserve)!=int or reserve<0:raise ValueError('nonnegative reserve required')
        self.reserve=reserve
        self.h,self.p=h,p
        self.mode,self.budget=mode,budget
        if recycle and mode!='shield':raise ValueError('prefix budgets require protected borrowing')
        self.late,self.critical=late,critical
        self.recycle=recycle
        self.balance=0
        self.high=0
        self.latest=latest
        self.bill=0
        self.last=-1
        self.lanes={k:Lane(k) for k in sorted(keys,reverse=reverse)}
        self.days=[]

    def step(self,t,observations,closing=()):
        """observations[k] is 0 for quiet, 1 for change, 2 for request.
        Keys are precisely the queues present on this date. A queue in
        closing observes its final boundary but offers no slot after t.
        """
        assert t==self.last+1
        self.last=t
        active=[]
        closing=set(closing)
        assert closing<=observations.keys()
        for k,lane in self.lanes.items():
            if k not in observations:
                assert lane.clock is None and lane.spare is None
                continue
            event=observations[k]
            assert event in (0,1,2)
            lane.advance(t,event!=0,t+self.p-1 if event==2 else None,
                         self.h,self.mode!='eager')
            if k in closing:
                assert lane.clock is lane.physical is lane.spare is None and not lane.pending
            else:
                active.append(lane)
        reserved=sum(x.clock is not None for x in active)
        capacity=len(active)+min(len(active),self.reserve)
        committed=sum(x.physical is not None for x in active)
        assert committed<=reserved
        if self.recycle:
            slots=capacity-committed
            if self.budget is not None:
                slots=min(slots,self.budget-self.balance+reserved-committed)
        else:
            slots=capacity-reserved if self.mode!='fixed' else 0
            if self.budget is not None:slots=min(slots,self.budget-self.bill)
        assert slots>=0
        blocked=[x for x in active if x.first is not None]
        requests=[x for x in blocked if (not self.late or t+1==x.clock+self.h)
                  and (not self.critical or x.clock+2*self.h>x.first+self.p-1)]
        requests.sort(key=lambda x:((-x.first if self.latest else x.first),x.spare is None))
        for i,x in enumerate(requests):
            if i<slots:
                if x.spare is None:x.spare=t
                self.bill+=1
            else:
                x.cancel(t,'recall')
        paid=sum(x.spare is not None for x in active)
        real=committed+paid
        self.balance+=real-reserved
        self.high=max(self.balance,self.high)
        assert real<=capacity and real<=reserved+paid
        if self.recycle:assert self.budget is None or self.high<=self.budget
        else:assert reserved+paid<=capacity
        self.days.append((capacity,reserved,real,paid,len(blocked)))


def replay(histories,h,p,mode='shield',budget=None,reverse=False,latest=False,recycle=False,
           late=False,critical=False,reserve=0):
    ids={q.name for q in histories}
    assert len(ids)==len(histories)
    pool=Pool(ids,h,p,mode,budget,reverse,latest,recycle,late,critical,reserve)
    for q in histories:
        assert q.latest.keys()<=q.changes and all(t+p-1==r and r+h<=q.end for t,r in q.latest.items())
    for t in range(max(q.end for q in histories)+1):
        pool.step(t,{q.name:2 if t in q.latest else int(t in q.changes)
                     for q in histories if q.start<=t<=q.end},
                  (q.name for q in histories if q.end==t))
    for q in histories:
        x=pool.lanes[q.name]
        assert x.clock is x.physical is x.spare is None and not x.pending
        x.run.attempts.sort()
        assert audit_trial(x.run,q.changes,q.latest,h,q.end,2)
    return pool


def check_pool(pool,histories,h,base=None):
    """Reconstruct actual occupancy and compare each request to serial Guarded."""
    out=Counter()
    occ=Counter()
    base_load=Counter()
    releases=[]
    exposure=[]
    for q in histories:
        lane=pool.lanes[q.name]
        run=lane.run
        orig=base[q.name] if base is not None else single(q.changes,q.latest,h,q.end,'guarded')
        shadow=pool.mode!='eager'
        if shadow:assert lane.baseline==orig,(q.name,lane.baseline,orig)
        if pool.mode=='fixed' or pool.budget==0:assert run==orig
        for s,e in run.attempts:occ.update(range(s,e))
        for s,e in orig.attempts:base_load.update(range(s,e))
        info=metrics(run,q.changes,q.latest,h,q.end)
        assert info['missed']==0
        for k,v in info.items():
            if k in ('worst','peak'):out[k]=max(out[k],v)
            else:out[k]+=v
        b=changed_starts(q.changes,h)
        seen=set()
        charged=set()
        for left,right in zip(assignments(orig,q.changes,q.latest,h),
                              assignments(run,q.changes,q.latest,h),strict=True):
            a,u,x,lag0=left
            a1,v,y,lag=right
            assert a==a1
            out['faster']+=int(lag<lag0)
            out['slower']+=int(lag>lag0)
            out['spared']+=int(y<x)
            out['new_charged']+=int(y>x)
            if shadow:
                assert lag<=lag0 and y<=x
                if y:
                    assert v<=u and not any(t in q.changes for t in range(v+1,u+1))
            if lag!=lag0 or x!=y:exposure.append((q.name,a,u,v,x,y))
            if y:charged.add((v,u))
            seen.add(v)
        assert seen==set(run.cuts)
        if shadow:
            assert len(charged)==len({s for s,_ in charged})==len({u for _,u in charged})==info['exceptions']
            assert all(u in b for _,u in charged)
        for s,e,why in lane.loans:
            assert 0<e-s<h
            releases.append((q.name,s,e,why))
        out['avoided']+=len(b.intersection(orig.cuts))-info['exceptions']
        out['work_delta']+=run.work-orig.work
        out['attempt_delta']+=len(run.attempts)-len(orig.attempts)
    for k in ('faster','slower','spared','new_charged'):
        out.setdefault(k,0)
    out['fleet_peak']=max(occ.values(),default=0)
    out['slot_budget']=sum(z[0] for z in pool.days)
    if not pool.reserve:assert out['slot_budget']==sum(q.end-q.start for q in histories)
    out['bill']=pool.bill
    out['loans']=len(releases)
    out['transfers']=sum(z[-1]=='transfer' for z in releases)
    out['recalls']=sum(z[-1]=='recall' for z in releases)
    out['invalidated']=sum(z[-1]=='change' for z in releases)
    assert sum(e-s for _,s,e,_ in releases)==pool.bill==sum(z[3] for z in pool.days)
    assert sum(occ.values())==out['work']
    assert pool.budget is None or (pool.high if pool.recycle else pool.bill)<=pool.budget
    out['max_delta']=max_delta=delta=0
    for t,(n,reserved,actual,borrowed,demand) in enumerate(pool.days):
        open_count=sum(q.start<=t<q.end for q in histories)
        assert n==open_count+min(open_count,pool.reserve)
        assert actual==occ[t]<=n
        delta+=actual-base_load[t]
        max_delta=max(max_delta,delta)
        if pool.mode!='eager':
            assert reserved==base_load[t] and actual<=reserved+borrowed
    out['max_delta']=max_delta
    if pool.mode!='eager':
        assert pool.high==max_delta and pool.balance==delta==out['work_delta']
        assert out['work_delta']<=out['bill'] and out['avoided']>=0
    return dict(out),releases,exposure

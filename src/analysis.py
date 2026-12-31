"""Pre-specified historical comparisons and diagnostics, using integer counts."""
from __future__ import annotations
from bisect import bisect_left, bisect_right
from collections import defaultdict, Counter
from datetime import date
from itertools import product

from .dependencies import describe
from .effort import obligations
from .reviews import reviews
from .standby import diagnostics
from .audit import conflicts
from .panel import DEBIAN, UBUNTU, Trace, build, higher
from .schedule import (stagebound, verify, changed_starts, certificate, oracle, single,
                       score, periodic, preferred, Run)

H=3
D=7
LAGS=(1,3,7,14)
FLAGS=('linked','cve','listed','prior','kev','kev_prior','listed_cve','listed_prior')

def requests(tr, h=H, d=D, predicate=None, horizon=None):
    """The first day establishes the baseline. End-of-panel changes remain visible."""
    limit=tr.size-1-(d if horizon is None else horizon)
    return {a:a+d-h for a,row in tr.changes.items() if a<=limit and row['trigger']
            and (predicate is None or predicate(a,row))}

def drift(tr):
    """All starts, plus the subset of starts prompted by a security advancement."""
    changes=sorted(tr.changes)
    arrivals=tr.arrivals
    for h in LAGS:
        bad=changed_starts(changes,h)
        for kind in ('calendar','trigger'):
            cuts=[i for i in range(tr.size-h) if kind=='calendar' or i in arrivals]
            endpoints=path=own=others=both=pairs=affected=0
            for i in cuts:
                stale=tr.stamps[i]!=tr.stamps[i+h]
                visited=tr.impact(i,h)
                assert bool(visited)==(i in bad)
                assert not stale or visited
                endpoints+=int(stale)
                path+=int(bool(visited))
                if kind=='trigger':
                    names=arrivals[i]
                    own+=int(bool(visited&names))
                    others+=int(bool(visited-names))
                    both+=int(bool(visited&names) and bool(visited-names))
                    pairs+=len(names)
                    affected+=len(visited&names)
            yield dict(**tr.tags,h=h,starts=kind,n=len(cuts),different=endpoints,
                       changed=path,returned=path-endpoints,same_binary=own,
                       other_only=others-both,mixed=both,advances=pairs,replaced=affected)

def detail(tr,run,latest,h,withdrawals):
    """For each release distinguish assigned requests, subsequent changes and lag."""
    queue=sorted(latest)
    p=0
    bycut={}
    for cut in run.cuts:
        j=bisect_right(queue,cut,lo=p)
        assigned=queue[p:j]
        if not assigned:
            raise ValueError('release without pending work')
        demand=set()
        below=set()
        for a in assigned:
            for n in tr.changes[a]['trigger']:
                demand.add(n)
                proposed=tr.changes[a]['delta'][n][1]
                tested=proposed
                for q in range(a+1,cut+1):
                    if q in tr.changes and n in tr.changes[q]['delta']:
                        tested=tr.changes[q]['delta'][n][1]
                if higher(proposed,tested):
                    below.add(n)
        touched=tr.impact(cut,h)
        intervening=[q for q in range(cut+1,cut+h+1) if q in tr.changes]
        later=set().union(*(tr.changes[q]['trigger'] for q in intervening))
        drops=set()
        for q in intervening:
            drops.update(withdrawals.get(q,()))
        stale=int(bool(intervening))
        bycut[cut]=dict(first=assigned[0],batch=len(assigned),exception=stale,
            days_behind=cut+h-intervening[0]+1 if stale else 0,
            on_release=int(stale and intervening[0]==cut+h),events=len(intervening),
            changed_names=len(touched),new_security=int(bool(later)),
            requested_changed=int(bool(touched&demand)),requested_count=len(touched&demand),
            below_floor=int(bool(below)),left_lists=int(bool(drops)),
            requested_left=int(bool(demand&drops)),changed='|'.join(sorted(touched)),
            demanded='|'.join(sorted(demand)),intervening='|'.join(str(tr.days[q]) for q in intervening))
        p=j
    return bycut

def evaluate(tr):
    """Replay one trace. Integer components can be pooled without rounding."""
    rows=defaultdict(list)
    acts=set(tr.changes)
    end=tr.size-1
    withdrawals=defaultdict(set)
    for r in tr.transitions:
        if not r['prior_available']:
            withdrawals[(date.fromisoformat(r['date'])-tr.days[0]).days].add(r['binary'])
    rows['inventory'].append(dict(**tr.tags,first=str(tr.days[0]),last=str(tr.days[-1]),
        days=tr.size,**tr.info))
    rows['drift'].extend(drift(tr))
    rows['transitions'].extend(tr.transitions)
    rows['states'].extend(dict(**tr.tags,date=str(day),digest=tr.stamps[t],
        change=int(t in acts),trigger=int(t in tr.changes and bool(tr.changes[t]['trigger'])))
        for t,day in enumerate(tr.days))
    latest=requests(tr)
    imp,forced,witness=certificate(acts,latest,H)
    assert not imp
    forced=set(forced)
    main=stagebound(acts,latest,H)
    verify(main,acts,latest,H)
    assert len(main.witnesses)==len(witness)
    rows['effort'].append(dict(**tr.tags,**obligations(main,acts,latest,H)))
    rows['conflicts'].extend(conflicts(tr,main,latest,H))
    rows['reviews'].extend(dict(**tr.tags,**r) for r in reviews(main,acts,latest,H))
    rows['standby'].extend(diagnostics(tr,main,acts,latest,H,rows['alert_windows'],rows['backup_work']))
    modes={'StageBound':main,'Oracle':oracle(acts,latest,H),'Oracle1':oracle(acts,latest,H,True)}
    modes['Protect']=oracle(acts,latest,H,protect=True)
    modes['Protect1']=oracle(acts,latest,H,serial=True,protect=True)
    for rule in ('restart','guarded','immediate','batch'):
        modes[rule]=single(acts,latest,H,end,rule)
    for period in (D-H+1,7):
        for phase in range(period):
            # phase 0 is anchored to Monday 1970-01-05 for both periods.
            shift=(tr.days[0]-date(1970,1,5)).days
            modes[f'P{period}.{phase}']=periodic(latest,H,end,period,(phase-shift)%period)
    for weekday in range(7):
        modes[f'W{weekday}']=preferred(latest,H,end,(weekday-tr.days[0].weekday())%7)
    core={}
    for policy,run in modes.items():
        assert run is not None,policy
        metrics=score(run,acts,latest,H,end)
        if policy=='restart':
            assert metrics['missed']==len(forced) and not metrics['exceptions']
        elif not policy.startswith('P7'):
            assert metrics['missed']==0
        if policy in ('StageBound','Oracle','Protect'):
            assert metrics['exceptions']==len(witness)
        releases=detail(tr,run,latest,H,withdrawals)
        extra={k:sum(item[k] for item in releases.values()) for k in
            ('days_behind','events','on_release','new_security','requested_changed',
             'requested_count','below_floor','left_lists','requested_left')}
        assert sum(x['exception'] for x in releases.values())==metrics['exceptions']
        exc_req=sum(x['batch'] for x in releases.values() if x['exception'])
        if policy=='Protect':
            assert exc_req==len(forced)
        if policy=='StageBound':
            assert len(forced)<=exc_req<=(D-H+1)*len(witness)
        rows['policies'].append(dict(**tr.tags,policy=policy,**metrics,**extra,requests_exposed=exc_req))
        if policy in ('StageBound','guarded','immediate','batch','Oracle','Oracle1','Protect','Protect1'):
            for s,r in releases.items():
                rows['releases'].append(dict(**tr.tags,policy=policy,cut=str(tr.days[s]),
                    release=str(tr.days[s+H]),**(r|dict(first=str(tr.days[r['first']])))))
        if policy=='StageBound':
            core=releases
            for s,e in run.attempts:
                rows['work'].append(dict(**tr.tags,cut=str(tr.days[s]),stop=str(tr.days[e]),
                    days=e-s,promoted=int(s in releases)))
    bydate=defaultdict(dict)
    for t in tr.transitions:
        if t['security']:
            bydate[t['date']][t['binary']]=t
    for a,b in latest.items():
        served=main.cuts[bisect_left(main.cuts,a)]
        row=tr.changes[a]
        claims=bydate[str(tr.days[a])]
        assert set(claims)==set(row['trigger'])
        quiet=[s for s in range(a,b+1) if not tr.impact(s,H)]
        assert (not quiet)==(a in forced)
        # Identify the effect of a fourth test day on the same observed dates.
        # Shortening the limit by one day removes the final start. Extending it
        # by one day when testing for four days retains the original five starts.
        assert (H,D)==(3,7) and b==a+4
        shorter=int(not any(s<b for s in quiet))
        longer=int(not any(not tr.impact(s,H+1) for s in range(a,b)))
        extended=(int(not any(not tr.impact(s,H+1) for s in range(a,b+1)))
                  if a+D+1<=end else -1)
        assert int(a in forced)<=shorter<=longer and extended<=longer
        baseline={}
        for key,policy in modes.items():
            cuts=policy.cuts
            i=bisect_left(cuts,a)
            baseline[key]=(cuts[i]-a+H if i<len(cuts) else -1)
        assert (baseline['restart']>D or baseline['restart']==-1)==(a in forced)
        rows['requests'].append(dict(**tr.tags,date=str(tr.days[a]),day=a,
            weekday=tr.days[a].weekday(),n=len(row['trigger']),binary='|'.join(row['trigger']),
            notices='|'.join(sorted(set(n for t in claims.values() for n in t['notices'].split('|') if n))),
            **{k:int(row[k]) for k in FLAGS},forced=int(a in forced),witness=int(a in main.witnesses),
            cut=str(tr.days[served]),exception=core[served]['exception'],
            same=int(bool(set(row['trigger'])&tr.impact(served,H))),
            quiet_starts=len(quiet),quiet_dates='|'.join(str(tr.days[s]) for s in quiet),
            in_sweep=int(a+28<=end),forced_3_6=shorter,forced_4_7=longer,
            forced_4_8=extended,**baseline))
    rows['sweep'].extend(sweep(tr,acts))
    grid={(r['h'],r['d']):r for r in rows['sweep']}
    eligible=[r for r in rows['requests'] if r['in_sweep']]
    for setting,field in [((3,7),'forced'),((3,6),'forced_3_6'),
                          ((4,7),'forced_4_7'),((4,8),'forced_4_8')]:
        assert grid[setting]['triggers']==len(eligible)
        assert grid[setting]['forced']==sum(row[field] for row in eligible)
    rows['sensitivity'].extend(sensitivity(tr,acts))
    rows['calendar'].extend(calendar(tr,acts))
    return rows

def sweep(tr,acts):
    """Matched 28-day tail exclusion at every duration and deadline combination."""
    end=tr.size-1
    for h in (1,2,3,4,5,6,7,10,14):
        for d in [*range(h,15),21,28]:
            latest=requests(tr,h,d,horizon=28)
            sb=stagebound(acts,latest,h)
            verify(sb,acts,latest,h)
            imp,forced,witness=certificate(acts,latest,h)
            assert not imp and len(witness)==len(sb.witnesses)
            one=single(acts,latest,h,end,'guarded')
            opt=oracle(acts,latest,h,True)
            a=score(sb,acts,latest,h,end)
            b=score(one,acts,latest,h,end)
            assert not a['missed'] and a['exceptions']==len(witness)
            if d>=2*h-1:
                assert not b['missed'] and opt is not None
            slow=score(opt,acts,latest,h,end)['exceptions'] if opt is not None else -1
            if slow!=-1:
                assert slow>=a['exceptions']
            yield dict(**tr.tags,h=h,d=d,forced=len(forced),**a,
                       serial_misses=b['missed'],serial_exceptions=b['exceptions'],
                       serial_optimum=slow)

def sensitivity(tr,acts):
    """Vary the security-admission evidence. All other changes still invalidate."""
    end=tr.size-1
    full=requests(tr)
    filters={'all':full}
    for flag in FLAGS:
        if flag.startswith(('kev', 'listed_')) and tr.series in DEBIAN:
            continue
        filters[flag]=requests(tr,predicate=lambda a,row:row[flag])
    for lag in (28,90,180,365):
        filters[f'recent{lag}']={a:b for a,b in full.items() if a<=lag}
    # A tighter, retrospective deadline on CVE-linked days exercises heterogeneous windows.
    filters['mixed']={a:(a+2 if tr.changes[a]['cve'] else b) for a,b in full.items()}
    for name,latest in filters.items():
        sb=stagebound(acts,latest,H)
        verify(sb,acts,latest,H)
        imp,forced,c=certificate(acts,latest,H)
        assert not imp and len(c)==len(sb.witnesses)
        m=score(sb,acts,latest,H,end)
        assert not m['missed'] and m['exceptions']==len(c)
        yield dict(**tr.tags,subset=name,forced=len(forced),
                   forced_original=sum(a in full and not any(not tr.impact(s,H)
                      for s in range(a,full[a]+1)) for a in latest),**m)
    # The same nominal test duration with promotion immediately before today's update.
    # A trial is invalid only by changes strictly before its promotion. Each stale
    # start still costs one and has the same deadline interval.
    imp,forced,c=certificate(acts,full,H-1)
    sb=stagebound(acts,full,H-1)
    assert not imp and len(c)==len(sb.witnesses)
    successful=set(sb.cuts)
    amended=Run(sb.cuts,[(s,e+int(s in successful)) for s,e in sb.attempts])
    m=score(amended,acts,full,H,end)
    m.update(exceptions=len(c))
    yield dict(**tr.tags,subset='release_first',forced=len(forced),forced_original=-1,**m)

def calendar(tr,acts,deadlines=(7,9,14)):
    """Common restricted promotion calendars. Report infeasible triggers separately."""
    end=tr.size-1
    for d in deadlines:
        latest=requests(tr,H,d)
        for kind in ['daily','weekday']+['weekly'+str(i) for i in range(7)]:
            ok=set(range(end-H+1))
            if kind=='weekday':
                ok={s for s in ok if tr.days[s+H].weekday()<5}
            if kind.startswith('weekly'):
                ok={s for s in ok if tr.days[s+H].weekday()==int(kind[-1])}
            imp,forced,c=certificate(acts,latest,H,ok)
            valid={a:b for a,b in latest.items() if a not in set(imp)}
            sb=stagebound(acts,valid,H,ok)
            verify(sb,acts,valid,H,ok)
            opt=oracle(acts,valid,H,allowed=ok)
            assert opt and score(opt,acts,valid,H,end)['exceptions']==len(c)
            assert len(c)==len(sb.witnesses)
            first=Run.finished(sorted({min(t for t in range(a,b+1) if t in ok)
                                      for a,b in valid.items()}),H)
            m=score(sb,acts,valid,H,end)
            n=score(first,acts,valid,H,end)
            assert not m['missed'] and not n['missed']
            bad=changed_starts(acts,H)
            charged=sum(sb.cuts[bisect_left(sb.cuts,a)] in bad for a in valid)
            assert charged>=len(forced)
            yield dict(**tr.tags,h=H,d=d,calendar=kind,arrivals=len(latest),requests_exposed=charged,
                       infeasible=len(imp),forced=len(forced),**m,
                       first_exceptions=n['exceptions'],first_peak=n['peak'])

def matches(left,right):
    """Paired exact security advancements shared by two observed traces."""
    assert left.days==right.days and left.profile==right.profile and left.series==right.series
    x=requests(left)
    y=requests(right)
    def keys(tr,t):
        r=tr.changes[t]
        return {(n,r['delta'][n][1]) for n in r['trigger']}
    def bad(tr,t):
        return int(all(tr.impact(s,H) for s in range(t,t+D-H+1)))
    for a in sorted(set(x)|set(y)):
        l=keys(left,a) if a in x else set()
        r=keys(right,a) if a in y else set()
        yield dict(series=left.series,profile=left.profile,
            left=left.engine+'-'+left.scope,right=right.engine+'-'+right.scope,
            date=str(left.days[a]),n_left=len(l),n_right=len(r),shared=len(l&r),
            identical=int(l==r),forced_left=bad(left,a) if l else -1,
            forced_right=bad(right,a) if r else -1,
            changed_left=int(bool(left.impact(a,H))),changed_right=int(bool(right.impact(a,H))))

def safe(tr, latest, h):
    """Demand-specific guard on each possible start in a deadline window.

    For the trigger binaries, require at least the requested version at
    the cut and no further change during validation. Each request may be
    covered independently in a first check. Then test simultaneous
    first coverage under a requested-name veto, also with one slot.
    """
    allowed={a:set() for a in latest}
    stats=Counter()
    for a,b in latest.items():
        proposals={n:tr.changes[a]['delta'][n][1] for n in tr.changes[a]['trigger']}
        floor=proposals.copy()
        ok=quiet=available=moves=0
        for s in range(a,b+1):
            if s>a and s in tr.changes:
                for n,(u,v) in tr.changes[s]['delta'].items():
                    if n in floor:
                        floor[n]=v
            touched=tr.impact(s,h)
            valid=all(not higher(v,floor[n]) for n,v in proposals.items())
            if valid:
                available+=1
                if not touched:
                    quiet+=1
                if not (touched&proposals.keys()):
                    ok+=1
                    allowed[a].add(s)
            if any(floor[n]!=v for n,v in proposals.items()):
                moves+=1
        assert available>0
        stats.update(triggers=1,floor_lost=int(available<b-a+1),changed_before_last=int(moves>0),
                     without_quiet=int(not quiet),without_guard=int(not ok))
    summary=dict(**tr.tags,**{k:stats[k] for k in ('triggers','floor_lost','changed_before_last',
                                                   'without_quiet','without_guard')})
    bad=changed_starts(tr.changes,h)
    for variant,serial in [('joint',False),('serial',True)]:
        opt=oracle(tr.changes,latest,h,serial=serial,protect=True,permitted=allowed)
        summary[variant+'_feasible']=int(opt is not None)
        if opt is None:
            for field in ('exceptions','charged','promotions','delay'):
                summary[variant+'_'+field]=-1
            summary[variant+'_cuts']=''
        else:
            m=score(opt,tr.changes,latest,h,tr.size-1)
            assert m['missed']==0 and (not serial or m['peak']<=1)
            chosen={a:opt.cuts[bisect_left(opt.cuts,a)] for a in latest}
            assert all(s in allowed[a] for a,s in chosen.items())
            for field in ('exceptions','promotions','delay'):
                summary[variant+'_'+field]=m[field]
            summary[variant+'_charged']=sum(s in bad for s in chosen.values())
            summary[variant+'_cuts']='|'.join(str(tr.days[s]) for s in opt.cuts)
    return summary

def one_series(job):
    series,fields=job
    rows=defaultdict(list)
    keys={}
    for scope in fields:
        traces,archive=build(series,scope)
        rows['dependencies'].extend(describe(series,scope,traces,H))
        for pocket,(n,files,states) in archive.items():
            rows['archive'].append(dict(series=series,scope=scope,pocket=pocket,observations=n,
                                        files=files,states=states))
        for tr in traces:
            keys[(tr.scope,tr.engine,tr.profile)]=tr
            for k,values in evaluate(tr).items():
                rows[k].extend(values)
            rows['guard'].append(safe(tr,requests(tr),H))
    for (scope,engine,profile),trace in keys.items():
        if engine=='apt':
            rows['matched'].extend(matches(trace,keys[(scope,'candidate',profile)]))
        if scope=='security' and ('both',engine,profile) in keys:
            rows['matched'].extend(matches(trace,keys[('both',engine,profile)]))
    if (series in UBUNTU and set(fields)=={'both','security'}) or series in DEBIAN:
        from .variants import phases,solver_counts,stamps
        rows['timestamps'].extend(stamps(series))
        rows['simulations'].extend(solver_counts(series))
        if series in UBUNTU:
            rows['timing'].extend(phases(series,keys,rows['weekly'],rows['openings']))
            from .expanded import compare
            for sc in ('add','addboth'):
                compare(series,sc,keys,rows)
    return dict(rows)

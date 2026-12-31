"""Robustness to image age, release timestamps, clock resolution and archive coverage."""
from datetime import datetime,timezone
from collections import Counter
from statistics import median
from .archive import UBUNTU,DEBIAN,REFRESH,read,source,plans,records
from .panel import build
from .full_inputs import compare as compare_full
from .schedule import stagebound,score,verify,certificate,oracle,single
from .analysis import requests,H,D,calendar

def stamps(series):
    """Signed UTC release dates compared with the archive's nominal lookup keys."""
    for pocket in ('base','security')+(('updates',) if series in UBUNTU else ()):
        daily=read(series+'.'+pocket)['days']
        late=diff=backward=0
        offsets=[]
        previous=None
        for row in daily:
            d,pub,_,digest,size,k=row
            when=datetime.fromisoformat(pub)
            label=datetime.fromisoformat(d).replace(tzinfo=timezone.utc)
            delta=int((when-label).total_seconds())
            offsets.append(delta)
            late+=int(delta>0)
            if previous:
                diff+=int(delta>0 and row[3]!=previous[3])
                backward+=int(when<datetime.fromisoformat(previous[1]))
            previous=row
        yield dict(series=series,pocket=pocket,records=len(daily),late=late,late_changed=diff,
                   regressions=backward,first_date=daily[0][0],last_date=daily[-1][0],
                   minimum=min(offsets),median=median(offsets),maximum=max(offsets))

def openings(tr):
    """Hold all half-day events fixed and change only which starts are eligible."""
    assert tr.scope == 'twice'
    h, d = H*2, D*2
    latest = requests(tr,h,d)
    changes = set(tr.changes)
    end = tr.size - 1
    full = set(range(end-h+1))
    both_forced = None
    for calendar, hours in [('both',(0,12)),('midnight',(0,)),('noon',(12,))]:
        allowed = {t for t in full if tr.days[t].hour in hours}
        assert all(tr.days[t+h].hour == tr.days[t].hour for t in allowed)
        conflict, forced, disjoint = certificate(changes,latest,h,allowed)
        assert not conflict
        if both_forced is None:
            both_forced = set(forced)
        assert both_forced <= set(forced)
        online = stagebound(changes,latest,h,allowed)
        verify(online,changes,latest,h,allowed)
        metrics = score(online,changes,latest,h,end)
        offline = oracle(changes,latest,h,allowed=allowed)
        check = score(offline,changes,latest,h,end)
        assert not metrics['missed'] and not check['missed']
        assert metrics['exceptions'] == check['exceptions'] == len(disjoint)
        yield dict(**tr.tags,calendar=calendar,h=h,d=d,changes=len(changes),
                   forced=len(forced),additional_forced=len(set(forced)-both_forced),
                   offline_exceptions=check['exceptions'],**metrics)


def phases(series,baseline,weekday_rows,opening_rows):
    """Alternate frames use the same physical test durations and deadline."""
    def yield_core(tr,old):
        scale=2 if tr.scope=='twice' else 1
        h,d=H*scale,D*scale
        cohort=requests(tr,h,d)
        _,forced,disjoint=certificate(tr.changes,cohort,h)
        release=stagebound(tr.changes,cohort,h)
        verify(release,tr.changes,cohort,h)
        metrics=score(release,tr.changes,cohort,h,tr.size-1)
        assert not metrics['missed'] and metrics['exceptions']==len(disjoint)
        drift=sum(bool(tr.impact(a,h)) for a in cohort)
        serial=single(tr.changes,cohort,h,tr.size-1,'guarded')
        score1=score(serial,tr.changes,cohort,h,tr.size-1)
        shifts=0
        if old:
            assert old.days[0]==tr.days[0] and tr.size==old.size
            shifts=sum(a!=b for a,b in zip(old.stamps,tr.stamps))
        else:
            shifts=-1
        return dict(**tr.tags,start=str(tr.days[0]),end=str(tr.days[-1]),ticks=tr.size,
                    installed=tr.info['installed'],h=h,d=d,baseline_differences=shifts,
                    changes=len(tr.changes),drift=drift,forced=len(forced),**metrics,
                    one_exceptions=score1['exceptions'],one_missed=score1['missed'])
    for scope in ('security','both','early','noon','twice','aligned','old','refresh'):
        traces=([v for (field,engine,_),v in baseline.items() if field==scope and engine=='apt']
                if scope in ('security','both') else build(series,scope)[0])
        for tr in traces:
            if tr.engine!='apt':
                continue
            old=None
            if scope in ('early','noon','aligned'):
                old=baseline[('both' if scope=='aligned' else 'security','apt',tr.profile)]
            yield yield_core(tr,old)
            if scope=='twice':
                opening_rows.extend(openings(tr))
            if old is not None:
                for r in calendar(tr,set(tr.changes),deadlines=(9,)):
                    if r['calendar'].startswith('weekly'):
                        assert r['infeasible']==0 and r['peak']<=1
                        assert r['exceptions']==r['first_exceptions']
                        weekday_rows.append(r)

def solver_counts(series):
    """Count distinct inputs and check full-index observations by profile."""
    observations=read("unabridged")
    previous={}
    for scope in (('security',) if series in DEBIAN else ('security','both','timing','aligned','refresh','add','addboth')):
        panels,keys=records(series,scope)
        cached=read(f'apt.{series}.{scope}')
        assert cached.keys()==keys.keys()
        profiles=1 if series in DEBIAN else 2
        assert all(len(p)==profiles for p in cached.values())
        full=compare_full(series,scope,panels,cached,observations,previous)
        yield dict(series=series,scope=scope,states=len(keys),profiles=profiles,
                   simulations=len(keys)*profiles,**full)

def spot_checks():
    """Compare the original unabridged APT controls with their projections."""
    aud=read('full-input-checks')
    for name,items in sorted(aud.items()):
        scope='security' if name=='debian' else name
        for series in (DEBIAN if name=='debian' else UBUNTU):
            db=source(series,scope)
            checks=[i for i in items if i['series']==series]
            sec=db['security']['days']
            assert [i['index'] for i in checks]==[0,len(sec)//2,len(sec)-1]
            table=plans(series,scope,db)
            for r in checks:
                assert table[r['key']]==r['plans'] and sec[r['index']][0]==r['day']
                for profile,upgrades in r['plans'].items():
                    yield dict(series=series,scope=scope,profile=profile,date=r['day'],
                               upgrades=len(upgrades),matched=1)

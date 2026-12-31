"""Human-readable evidence for individual exceptions and shared dates."""
from bisect import bisect_right
from itertools import groupby

def conflicts(trace,run,latest,h):
    """For each reservation, list the invalidating event at every legal start."""
    times=sorted(trace.changes)
    def next_change(t):
        i=bisect_right(times,t)
        return times[i] if i<len(times) else trace.size+h
    flags=[s for s in run.cuts if next_change(s)<=s+h]
    assert len(flags)==len(run.witnesses)
    prior=-1
    for a,cut in zip(run.witnesses,flags):
        limit=latest[a]
        q=next_change(cut)
        assert prior<a<=cut<=limit<q<=cut+h
        prior=limit
        for start in range(a,limit+1):
            event=next_change(start)
            assert start<event<=min(start+h,q)
            yield dict(**trace.tags,arrival=str(trace.days[a]),deadline=str(trace.days[limit+h]),
                       tested=str(trace.days[cut]),decision=str(trace.days[q]),
                       released=str(trace.days[cut+h]),possible_start=str(trace.days[start]),
                       invalidated=str(trace.days[event]),names='|'.join(sorted(trace.changes[event]['delta'])),
                       advance='|'.join(trace.changes[event]['trigger']))

def pooled(rows):
    """Descriptive sums. Keep distributions, resolver policies and pockets apart."""
    def tag(r):
        return ('Debian' if r['series'] in ('bookworm','trixie') else 'Ubuntu',
                r['scope'],r['engine'],'media' if r['profile']=='desktop' else 'cloud')
    def group(table):
        data=sorted(rows[table],key=tag)
        return {k:list(g) for k,g in groupby(data,tag)}
    collections={t:group(t) for t in ['inventory','policies','requests','effort','drift']}
    for key,items in collections['inventory'].items():
        dist,scope,engine,profile=key
        base=dict(distribution=dist,scope=scope,engine=engine,profile=profile)
        req=collections['requests'][key]
        eff=collections['effort'][key]
        starts=[s for s in collections['drift'][key] if s['h']==3 and s['starts']=='trigger']
        roll=dict(templates=len(items),days=sum(r['days'] for r in items),
                  changes=sum(r['changes'] for r in items),advances=sum(r['trigger_pairs'] for r in items),
                  immediate_starts=sum(r['n'] for r in starts),drift=sum(r['changed'] for r in starts),
                  other_only=sum(r['other_only'] for r in starts),returned=sum(r['returned'] for r in starts),
                  requests=len(req),request_dates=len({r['date'] for r in req}),
                  forced=sum(r['forced'] for r in req),
                  forced_dates=len({r['date'] for r in req if r['forced']}),
                  witnesses=sum(r['witness'] for r in req),
                  cve=sum(r['cve'] for r in req),prior=sum(r['prior'] for r in req),
                  work_lb=sum(r['lower'] for r in eff),
                  stagebound_active=sum(r['active_days'] for r in eff),
                  stagebound_extra=sum(r['additional_slot_days'] for r in eff))
        for policy,obs in groupby(sorted(collections['policies'][key],key=lambda x:x['policy']),
                                  lambda x:x['policy']):
            jobs=list(obs)
            assert sum(r['triggers'] for r in jobs)==len(req)
            total={k:sum(r[k] for r in jobs) for k in (
                'promotions','exceptions','missed','censored','attempts','work','delay',
                'requests_exposed','requested_changed','below_floor','on_release')}
            if policy=='StageBound':
                assert total['exceptions']==roll['witnesses'] and total['work']>=roll['work_lb']
                assert total['requests_exposed']==sum(r['exception'] for r in req)
            yield dict(**base,**roll,policy=policy,**total,max_peak=max(r['peak'] for r in jobs),
                       worst=max(r['worst'] for r in jobs))

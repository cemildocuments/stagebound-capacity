"""Sensitivity to APT's permission to add dependencies during upgrade."""
from __future__ import annotations
from datetime import date
from collections import defaultdict
from hashlib import sha256
from .archive import read,source,plans,key
from .panel import project,higher,Trace
from .analysis import H,D,requests,matches
from .schedule import stagebound,single,oracle,verify,score,certificate

def extended(series,scope):
    """Keep the installed-name admission rule. Hash all selected additions."""
    db=source(series,scope)
    apt=plans(series,scope,db)
    profiles=read('profiles')
    base={k:profiles[series+'-'+k]['installed'] for k in ('server','minimal')}
    names=set().union(*base.values())
    for plan in apt.values():
        for jobs in plan.values():
            names.update(jobs)
    ledger={}
    pockets={p:project(suite,names,ledger) for p,suite in db.items()}
    dates=[date.fromisoformat(row[0]) for row in db['security']['days']]
    bh=pockets['base'][1][0]
    for profile,installed in base.items():
        tr=Trace(series,profile,'expanded',scope,dates,{},[],{},[])
        prev=None
        extras=set()
        with_new=new_separate=new_advances=additions=exits=0
        new_only=set()
        for i,day in enumerate(dates):
            sh=pockets['security'][1][i]
            uh=pockets['updates'][1][i] if 'updates' in pockets else '_'
            cur=key(series,sh,uh)
            upgrades=apt[cur][profile]
            added=upgrades.keys()-installed.keys()
            with_new+=bool(added)
            extras.update(added)
            if i and prev==upgrades:
                tr.stamps.append(tr.stamps[-1])
                continue
            sec=pockets['security'][0][sh]
            pool=pockets['base'][0][bh]|sec
            if uh!='_':
                pool=pool|pockets['updates'][0][uh]
            assert all((n,v) in pool and (n not in installed or higher(v,installed[n]))
                       for n,v in upgrades.items())
            content=''.join(n+'='+v+' '+ledger[n,v][2]+'\n' for n,v in sorted(upgrades.items()))
            tr.stamps.append(sha256(content.encode()).hexdigest())
            if i:
                before=installed|prev
                after=installed|upgrades
                delta={n:(before.get(n,''),after.get(n,'')) for n in sorted(before.keys()|after.keys())
                       if before.get(n)!=after.get(n)}
                assert delta
                required=set()
                new=set()
                for n,(u,v) in delta.items():
                    increase=bool(v) and (not u or higher(v,u))
                    admissions=increase and (n,v) in sec
                    if not u:
                        additions+=1
                    if not v:
                        exits+=1
                    if admissions and n in installed:
                        required.add(n)
                    elif admissions:
                        new.add(n)
                    tr.transitions.append(dict(**tr.tags,date=str(day),binary=n,old=u,new=v,
                        preinstalled=int(n in installed),increase=int(increase),security=int(admissions),
                        sha256=ledger[n,v][2] if v and v!=installed.get(n) else ''))
                tr.changes[i]={'trigger':sorted(required),'delta':delta}
                new_advances+=len(new)
                if new and not required:
                    new_only.add(i)
            prev=upgrades
        tr.info=dict(new_names=len(extras),new_days=with_new,additions=additions,exits=exits,
                     fresh_security=new_advances,new_only=len(new_only))
        yield tr,new_only

def compare(series,scope,base,rows):
    for tr,new_only in extended(series,scope):
        fixed=base['security' if scope=='add' else 'both','apt',tr.profile]
        assert fixed.days==tr.days
        rows['matched'].extend(matches(fixed,tr))
        rows['additional_transitions'].extend(tr.transitions)
        end=tr.size-1
        for include in (False,True):
            req=requests(tr)
            if include:
                req.update({i:i+D-H for i in new_only if i+D<=end})
            imp,forced,lower=certificate(tr.changes,req,H)
            sb=stagebound(tr.changes,req,H)
            verify(sb,tr.changes,req,H)
            m=score(sb,tr.changes,req,H,end)
            assert not imp and len(lower)==m['exceptions'] and not m['missed']
            joint=oracle(tr.changes,req,H,protect=True)
            assert score(joint,tr.changes,req,H,end)['exceptions']==len(lower)
            initial=score(single(tr.changes,req,H,end,'immediate'),tr.changes,req,H,end)
            drift=sum(bool(tr.impact(a,H)) for a in req)
            rows['additional'].append(dict(**tr.tags,trigger_set='all' if include else 'installed',
                days=tr.size,**tr.info,changed_states=sum(a!=b for a,b in zip(fixed.stamps,tr.stamps)),
                changes=len(tr.changes),drift=drift,forced=len(forced),**m,
                immediate=initial['exceptions']))

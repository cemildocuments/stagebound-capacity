#!/usr/bin/env python3
"""Descriptive paired comparisons from generated CSVs, using only the standard library."""
import argparse,csv
from collections import defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def rows(folder,name):
    with (folder/(name+'.csv')).open(encoding='utf-8',newline='') as f:
        for record in csv.DictReader(f):
            yield {k:int(v) if v.lstrip('-').isdigit() else v for k,v in record.items()}

def key(x):return x['group'],x['panel'],x['h'],x['d']
def show(titles,values):
    table=[titles]+[list(map(str,r)) for r in values]
    widths=[max(map(len,vec)) for vec in zip(*table)]
    for r in table:print('  '.join(s.ljust(w) if i==0 else s.rjust(w)
        for i,(s,w) in enumerate(zip(r,widths,strict=True))))
    print()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path,default=ROOT/'results')
    root=parser.parse_args().results
    p={key(r):r for r in rows(root,'promises')}
    f={(key(r),r['policy']):r for r in rows(root,'fleet')}
    for g,panel,h,d in [('ubuntu','original',3,7),('ubuntu','matched',3,5),
                         ('ubuntu','matched',2,4),('advisories','original',3,7)]:
        i=(g,panel,h,d)
        r=p[i]
        print(g,panel,'test',h,'deadline',d,'requests',f[i,'fixed']['triggers'])
        print('Approval minima   unrestricted',r['unrestricted'],
              '  promised dates',r['full_min'],'  dates and fleet',r['fleet_min'])
        names='policy exceptions charged attempts work faster slower new_charged'.split()
        show(names,([f[i,k][t] for t in names] for k in
                    ('fixed','late','shield','net','eager','net1','net4')))
    print('Matched grid   number of settings with each outcome')
    report=[]
    for g in dict.fromkeys(k[0] for k in p):
        cases=[i for i in p if i[0]==g and i[1]=='matched']
        assert len(cases)==73
        possible=sum(p[i]['fleet_min']<p[i]['guarded'] for i in cases)
        a=[f[i,'shield'] for i in cases]
        e=[f[i,'eager'] for i in cases]
        r=[f[i,'net'] for i in cases]
        assert all(t['avoided']>=0 and not t['slower'] and not t['new_charged'] for t in a+r)
        report.append([g,possible,sum(t['avoided']>0 for t in a),sum(t['avoided']>0 for t in r),
           sum(t['exceptions']==p[key(t)]['fleet_min'] for t in a),
           sum(t['work_delta']>0 for t in a),sum(t['faster']>0 for t in a),
           sum(t['slower']+t['new_charged']>0 for t in e)])
    show(['group','possible','shield_gain','reuse_gain','shield_opt','extra_work','faster','eager_harm'],report)
    print('Protected borrowing against alternatives at equal starts, work and peak occupancy')
    report=[]
    for g in dict.fromkeys(k[0] for k in p):
        cases=[i for i in p if i[0]==g and i[1]=='matched']
        for name in ('fixed','late'):
            def delta(i):return f[i,name]['exceptions']-f[i,'shield']['exceptions']
            same=[i for i in cases if all(f[i,name][k]==f[i,'shield'][k]
                  for k in ('attempts','work','fleet_peak'))]
            report.append([g,name,len(cases),sum(delta(i)>0 for i in cases),
                          sum(delta(i)<0 for i in cases),len(same),
                          sum(delta(i)>0 for i in same),sum(delta(i)==0 for i in same),
                          sum(delta(i)<0 for i in same)])
    show('group other all gain loss equal win tie lose'.split(),report)
    print('Burst and background changes   timing intervention')
    burst=list(rows(root,'burst_timing'))
    report=[]
    for flag in (1,0):
        selected=[v for v in burst if v['uninterrupted']==flag]
        report.append([flag,len(selected)]+[
            sum(v['shield_exceptions']<v[other+'_exceptions'] for v in selected)
            for other in ('fixed','late')]+[
            sum(v['shield_work']>v['fixed_work'] for v in selected),
            sum(v['shield_start']<v['fixed_start'] for v in selected)])
    show('uninterrupted cases beat_fixed beat_late extra_work earlier'.split(),report)
    cap=defaultdict(lambda:[0,0,0])
    for t in rows(root,'capacity'):
        if t['panel']!='matched' or t['group']!='ubuntu' or t['slots']>2:continue
        y=cap[t['slots'],t['rule'],t['h'],t['d']]
        for j,item in enumerate(('missed','exceptions','minimum')):y[j]+=t[item]
    print('Ubuntu matched grid   101 timing choices at fixed per-queue capacity')
    outcomes=defaultdict(lambda:[0,0,0])
    for (c,r,h,d),(missed,exc,opt) in cap.items():
        outcomes[c,r][2 if missed else int(exc!=opt)]+=1
    show(['rule','slots','optimal','costlier','any_miss'],([r,c]+o for (c,r),o in sorted(outcomes.items())))
    print('Ubuntu matched   three-day tests with five-day deadline')
    names='extra promised_min exceptions work charged faster'.split()
    show(names,([x[k] for k in names] for x in rows(root,'reserve') if
                key(x)==('ubuntu','matched',3,5) and x['policy']=='shield'))
    for table in ('finite_pool','random_pool'):
        b=[x for x in rows(root,table) if x['policy']=='shield']
        print(table,' '.join(k+'='+str(sum(item[k] for item in b))
              for k in ['cases','gain','saved_no_extra_work','harm','no_benefit_extra_work']))

if __name__=='__main__':main()

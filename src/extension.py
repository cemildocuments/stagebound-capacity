"""Deterministic order for the capacity, borrowing, and stress experiments."""
from .comparisons import GROUPS,NOTICES,read_histories,notice_histories,historical,scenarios
from .timing import timing_block,timing_blocks
from .stress import DESIGNS,finite,merge,family,independent,perturb,indistinguishable,contested

def schedule(workers,rows):
    # Each case starts from an empty system. Never reuse state or credit
    # from another history, distribution, scenario or budget.
    finite_jobs=[]
    for ix in range(len(DESIGNS)):
        blocks=27 if ix==0 else 16
        finite_jobs.append([workers.submit(finite,(ix,b,blocks)) for b in range(blocks)])
    epoch,ubuntu=read_histories(rows['states'],'ubuntu')
    pert=[workers.submit(perturb,(epoch,ubuntu,k,b,6)) for k in range(len(ubuntu)) for b in range(6)]
    hist=[]
    for group in GROUPS+NOTICES:
        if group in GROUPS:epoch,qs=read_histories(rows['states'],group)
        else:
            epoch,qs,info=notice_histories(group)
            if group=='advisories':rows['advisories']=info
        for case in scenarios():hist.append(workers.submit(historical,(group,epoch,qs,case)))
    fl=[workers.submit(family,23218+j,1000) for j in range(12)]
    single=[workers.submit(independent,18700+j,1000) for j in range(15)]
    burst=[workers.submit(timing_block,*bounds) for bounds in timing_blocks()]
    rows['lookahead']=list(indistinguishable())
    rows['contested']=list(contested())
    for ix,jobs in enumerate(finite_jobs):
        rows['finite_pool'].extend(merge(ix,[f.result() for f in jobs]))
        print('Verified',DESIGNS[ix][0],flush=True)
    for f in pert:rows['perturbations'].extend(f.result())
    rows['perturbations'].sort(key=lambda r:(r['queue'],r['added']))
    assert len(rows['perturbations'])==sum(e-s-len(c) for k,s,e,c,a in ubuntu)
    print('Verified single insertions',flush=True)
    for f in hist:
        for k,values in f.result().items():rows[k].extend(values)
    for f in fl:rows['random_pool'].extend(f.result())
    rows['random_cap']=[f.result() for f in single]
    for job in burst:rows['burst_timing'].extend(job.result())
    print('Verified capacity and borrowing comparisons',flush=True)

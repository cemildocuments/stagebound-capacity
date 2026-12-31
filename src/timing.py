"""Two queues, a fixed request burst and every continuation of background changes."""
from .pool import History, replay, check_pool

def timing_case(h,mask):
    if h<2 or not 0<=mask<1<<(2*h-1):
        raise ValueError('invalid case')
    u,end=2*h-1,3*h-1
    extra={h+1+k for k in range(2*h-1) if mask>>k&1}
    items=set(range(h+1))
    histories=[History('A',0,end,items|extra,{t:t+h-1 for t in items}),
               History('B',0,end,{0},{0:h-1})]
    row=dict(h=h,mask=mask,uninterrupted=int(not any(t<=u for t in extra)))
    # The simulation sees only the events already revealed. Calculate the
    # closed-form checks with the complete history after each replay.
    for name,params,earliest in [('fixed',{'mode':'fixed'},u),
                                 ('late',{'late':True},u-1),
                                 ('shield',{},h)]:
        state=replay(histories,h,h,**params)
        data,_,_=check_pool(state,histories,h)
        interruptions={t for t in extra if earliest<t<=u}
        start=max({earliest}|interruptions)
        assert state.lanes['A'].run.cuts==[h-1,start]
        assert state.lanes['B'].run.cuts==[0]
        assert data['exceptions']==1+int(any(start<t<=start+h for t in extra))
        assert data['charged']==h+data['exceptions']-1
        assert data['missed']==0 and data['fleet_peak']==2
        assert data['attempts']==h+2+len(interruptions)
        assert data['work']==4*h-1+start-earliest
        row[name+'_start']=start
        for key in ('exceptions','charged','attempts','work','fleet_peak'):
            row[name+'_'+key]=data[key]
    for key in ('start','exceptions','charged'):
        assert row['shield_'+key]<=row['late_'+key]<=row['fixed_'+key]
    for key in ('work','attempts'):
        assert (row['shield_'+key]==row['fixed_'+key])==bool(row['uninterrupted'])
    return row

def timing_block(h,first,stop):
    return [timing_case(h,m) for m in range(first,stop)]

def timing_blocks():
    for h in range(2,9):
        stop=1<<(2*h-1)
        for j in range(0,stop,1024):
            yield h,j,min(j+1024,stop)

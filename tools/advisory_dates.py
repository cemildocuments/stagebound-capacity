#!/usr/bin/env python3
"""Extract a calendar of notices from full public USN and DSA snapshots.

Optional provenance check. Supply the two source files on the command line.
Only dates, notice identifiers and release names enter the scheduling replay.
"""
from datetime import date,datetime,timedelta,timezone
from hashlib import sha256
from pathlib import Path
import argparse,bz2,json,lzma,re

UBUNTU={'precise':(2012,4),'trusty':(2014,4),'xenial':(2016,4),
        'bionic':(2018,4),'focal':(2020,4)}
DEBIAN={'wheezy':(2013,5),'jessie':(2015,4),'stretch':(2017,6),'buster':(2019,7)}
USN='https://usn.ubuntu.com/usn-db/database-all.json.bz2'
DSA='https://salsa.debian.org/security-tracker-team/security-tracker/-/raw/master/data/DSA/list'
MONTHS='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()

def month(y,m,n):
    year,zero=divmod(12*y+m-1+n,12)
    return date(year,zero+1,1)

def fingerprint(path):
    with path.open('rb') as f:
        h=sha256()
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def extract(usn,dsa):
    import ijson
    source=dict(usn=USN,usn_sha256=fingerprint(usn),dsa=DSA,dsa_sha256=fingerprint(dsa))
    queues={}
    for k,(y,m) in (UBUNTU|DEBIAN).items():
        first=month(y,m,1)
        last=month(y,m,31)-timedelta(days=1)
        queues[k]=dict(source='usn' if k in UBUNTU else 'dsa',start=str(first),
                       end=str(last),notices=[])
    def add(k,day,uid):
        lane=queues[k]
        if lane['start']<=str(day)<=lane['end']:
            lane['notices'].append([str(day),uid])
    with bz2.open(usn,'rb') as f:
        for uid,r in ijson.kvitems(f,''):
            day=datetime.fromtimestamp(float(r['timestamp']),tz=timezone.utc).date()
            for key in UBUNTU.keys()&r['releases'].keys():
                add(key,day,'USN-'+uid)
    for item in re.split(r'(?=^\[)',dsa.read_text(),flags=re.M):
        if not item.strip():continue
        m=re.match(r'^\[(\d+) ([a-zA-Z]+) (\d{4})\] (DSA-\d+-\d+)\b',item)
        if not m:
            assert not re.search(r'^\[[^]]*20(?:1[3-9]|2[0-2])\]',item),item[:80]
            continue
        d,mon,y,uid=m.groups()
        if not 2013<=int(y)<=2022:continue
        day=date(int(y),MONTHS.index(mon)+1,int(d))
        keys={k for k in re.findall(r'^[ \t]*\[(\w+)\][ \t]+-[ \t]+\S+[ \t]+[^\s<]+',item,re.M)}
        for key in DEBIAN.keys()&keys:add(key,day,uid)
    for key,q in sorted(queues.items()):
        q['notices'].sort()
        assert len({uid for d,uid in q['notices']})==len(q['notices'])>0
        print(key,q['start'],q['end'],len(q['notices']),len({d for d,_ in q['notices']}))
    return dict(source=source,queues=queues)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('usn',type=Path)
    parser.add_argument('dsa',type=Path)
    parser.add_argument('--write',type=Path,help='write a new extract instead of comparing the bundled one')
    args=parser.parse_args()
    result=extract(args.usn,args.dsa)
    if args.write:
        with lzma.open(args.write,'xt',encoding='utf-8') as f:
            json.dump(result,f,separators=(',',':'),sort_keys=True)
    else:
        with lzma.open(Path(__file__).resolve().parents[1]/'data/advisory_dates.json.xz','rt') as f:
            assert result==json.load(f)
        print('Source fingerprints and extracted records agree.')

if __name__=='__main__':main()

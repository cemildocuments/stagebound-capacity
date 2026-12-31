#!/usr/bin/env python3
"""Optional provenance check against signed historical package indexes.

Default sample: first, middle and last records of each selected day table.
Use supplied trusted keyrings with gpgv for an independent signature check.
With --local, read a prepopulated mirror without making network requests.
"""
from pathlib import Path
from email.utils import parsedate_to_datetime
from hashlib import sha256
from urllib.request import Request, urlopen
import argparse
import lzma
import re
import sys
import subprocess
import time
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.archive import read,UBUNTU,DEBIAN

KEEP=set(s.encode() for s in """Package Architecture Version Source Multi-Arch
 Status Priority Section Installed-Size Size SHA256 Filename Depends Pre-Depends
 Provides Breaks Conflicts Replaces Recommends Suggests Enhances Protected
 Essential Important Phased-Update-Percentage Build-Essential""".split())
UBUNTU_KEY='F6ECB3762474EDA9D21B7022871920D1991BC93C'
DEBIAN_KEYS={
    'bookworm':'4D64FEC119C2029067D6E791F8D2585B8783D481',
    'trixie':'41587F7DB8C774BCCF131416762F67A0B2C39DE4',
    'bookworm-security':'05AB90340C0C5E797F44A8C8254CF3B5AEC0A8F0',
    'trixie-security':'5E04A1E3223A19A20706E20F9904613D4CCE68C6'}
def projection(stanza):
    return b'\n'.join(r for r in stanza.split(b'\n') if r.split(b':',1)[0] in KEEP).decode('utf-8')

def signature(blob,suite,ring):
    k=DEBIAN_KEYS.get(suite,UBUNTU_KEY)
    with tempfile.TemporaryDirectory() as home:
        r=subprocess.run(['gpgv','--homedir',home,'--keyring',str(ring.resolve()),
                          '--status-fd','1','-'],input=blob,capture_output=True,check=True)
    digests=[line.split() for line in r.stdout.decode().splitlines() if 'VALIDSIG' in line]
    if not any(k in line for line in digests):
        raise ValueError('unexpected signer '+suite)

def release(blob,suite,row):
    day,date,digest,h,size,ident=row[:6]
    if sha256(blob).hexdigest()!=digest:
        raise ValueError(('different InRelease',suite,day))
    name='Codename' if suite in DEBIAN_KEYS else 'Suite'
    declared=re.search(('^'+name+r': (.*)$').encode(),blob,re.M)[1].decode().strip()
    when=parsedate_to_datetime(re.search(rb'^Date: (.*)$',blob,re.M)[1].decode()).isoformat()
    field=re.search(rb'^ ([a-f0-9]{64})\s+([0-9]+) main/binary-amd64/Packages.xz$',blob,re.M)
    if (declared,when,field[1].decode(),int(field[2]))!=(suite,date,h,size):
        raise ValueError(('signed metadata mismatch',suite,day))

def packages(raw,row,cards,states):
    h,size,ident=row[3:6]
    if len(raw)!=size or sha256(raw).hexdigest()!=h:
        raise ValueError(('index mismatch',row[0]))
    ids=states[ident]
    if sha256(' '.join(map(str,ids)).encode()).hexdigest()[:32]!=ident:
        raise ValueError('invalid state key')
    stanzas=lzma.decompress(raw).strip().split(b'\n\n')
    if len(stanzas)!=len(ids):
        raise ValueError('stanza count mismatch')
    for i,(card,ref) in enumerate(zip(stanzas,ids)):
        if projection(card)!=cards[ref]:
            raise ValueError(('projection mismatch',row[0],i))

def base_url(suite,stamp):
    if suite in DEBIAN_KEYS:
        name='debian-security' if suite.endswith('-security') else 'debian'
        return f'https://snapshot.debian.org/archive/{name}/{stamp}/dists/{suite}/'
    return f'https://snapshot.ubuntu.com/ubuntu/{stamp}/dists/{suite}/'

def download(url):
    for i in range(4):
        time.sleep((1,4,16,60)[i])
        try:
            req=Request(url,headers={'User-Agent':'StageBound/1.0 (historical archive audit)'})
            with urlopen(req,timeout=100) as reply:
                return reply.read()
        except OSError:
            if i==3:
                raise

def check(series,pocket,args):
    phase=pocket.endswith('.phase')
    label=series+'.'+pocket
    obj=read(label.split('.phase')[0])
    suite=obj['suite']
    if phase:
        more=read(label)
        if more['old']!=len(obj['cards']) or set(more['states']).intersection(obj['states']):
            raise ValueError('incorrect phase dictionary')
        obj['cards'].extend(more['cards'])
        obj['states'].update(more['states'])
        obj['days']=more['days']
    rows=obj['days']
    if not rows:
        print(label,'no extra timestamps')
        return
    if not args.all:
        rows=[rows[i] for i in sorted({0,len(rows)//2,len(rows)-1})]
    ring=args.debian_keyring if series in DEBIAN else args.ubuntu_keyring
    checked={}
    seen=set()
    for row in rows:
        stamp=row[7] if phase else row[0]+'T000000Z'
        url=base_url(suite,stamp)
        file=stamp if phase else row[0]
        blob=((args.local/'indices'/suite/(file+'.InRelease')).read_bytes()
              if args.local else download(url+'InRelease'))
        release(blob,suite,row)
        if ring and row[2] not in seen:
            signature(blob,suite,ring)
        seen.add(row[2])
        h=row[3]
        if h in checked:
            if checked[h]!=row[-1 if not phase else 5]:
                raise ValueError('state key changed for an identical file')
            continue
        raw=((args.local/'lists'/(h+'.xz')).read_bytes() if args.local
             else download(url+'main/binary-amd64/Packages.xz'))
        packages(raw,row,obj['cards'],obj['states'])
        checked[h]=row[5]
    print(label,len(rows),'lookups,',len(checked),'distinct packages files,',
          len(seen) if ring else 0,'signature checks',flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--series',choices=UBUNTU+DEBIAN,nargs='+',default=['focal'])
    ap.add_argument('--pocket',choices=['base','security','updates','security.phase','updates.phase'],
                    nargs='+',default=['security'])
    ap.add_argument('--all',action='store_true',help='sequentially check every selected lookup')
    ap.add_argument('--local',type=Path,help='mirror containing indices/ and lists/')
    ap.add_argument('--ubuntu-keyring',type=Path)
    ap.add_argument('--debian-keyring',type=Path)
    args=ap.parse_args()
    for series in args.series:
        for pocket in args.pocket:
            if series in DEBIAN and pocket not in ('base','security'):
                ap.error('Debian has base and security tables')
            check(series,pocket,args)

if __name__=='__main__':
    main()


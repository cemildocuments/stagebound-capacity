from datetime import date,timedelta
from hashlib import sha256
import lzma
import unittest
from src.analysis import requests,safe,drift
from src.audit import conflicts
from src.panel import Trace, higher, highest, identity, project
from src.schedule import stagebound
from tools.apt_replay import parse
from tools.verify_archive import packages,projection

def tiny():
    # The first name goes back to its installed version on day 2.
    days=[date(2025,1,1)+timedelta(days=i) for i in range(10)]
    changes={1:{'trigger':['liba'],'delta':{'liba':('1','2')}},
             2:{'trigger':[],'delta':{'liba':('2','1')}},
             4:{'trigger':['b'],'delta':{'b':('1','2')}},
             5:{'trigger':[],'delta':{'b':('2','1')}},
             7:{'trigger':['c'],'delta':{'c':('1','2')}}}
    stamps=list('abaacaaddd')
    return Trace('focal','server','apt','security',days,changes,stamps,{},[])

class InputTests(unittest.TestCase):
    def test_change_then_return(self):
        tr=tiny()
        all_three=next(r for r in drift(tr) if r['starts']=='calendar' and r['h']==3)
        self.assertGreater(all_three['returned'],0)
        self.assertEqual(all_three['n'],7)
        latest=requests(tr)
        self.assertEqual(latest,{1:5})
        self.assertEqual(safe(tr,latest,3)['floor_lost'],1)
        self.assertEqual(safe(tr,latest,3)['without_guard'],1)
        sb=stagebound(tr.changes,latest,3)
        rows=list(conflicts(tr,sb,latest,3))
        self.assertEqual(len(rows),5)
        self.assertEqual(rows[0]['decision'],'2025-01-08')
        self.assertEqual(rows[-1]['invalidated'],'2025-01-08')
        self.assertEqual(rows[-1]['advance'],'c')
        self.assertEqual(sb.cuts,[5])

    def test_exact_versions(self):
        self.assertTrue(higher('1:1.0-1','9.1'))
        self.assertTrue(higher('1.0','1.0~rc1'))
        self.assertTrue(higher('1.0-10','1.0-2'))
        self.assertEqual(highest({'a':'1:1','b':'1'},[('a','9.0'),('b','2'),('c','3')]),
                         {'a':'1:1','b':'2'})

    def test_conflicting_digests(self):
        h=sha256(b'0').hexdigest()[:32]
        card='Package: test\nArchitecture: amd64\nVersion: 1+b1\nSource: lib (1)\nSHA256: '+'a'*64
        db={'days':[[h]],'states':{h:[0]},'cards':[card]}
        self.assertEqual(identity(card)[:4],('test','1+b1','lib','1'))
        ledger={}
        project(db,{'test'},ledger)
        db['cards']=[card[:-1]+'b']
        with self.assertRaises(RuntimeError):
            project(db,{'test'},ledger)

    def test_ordered_projection(self):
        full=b'Package: x\nVersion: 3\nSection: libs\nDescription: utility\n more fields\n\n'
        raw=lzma.compress(full)
        h=sha256(b'0').hexdigest()[:32]
        row=['20250101','',None,sha256(raw).hexdigest(),len(raw),h]
        c=projection(full)
        self.assertEqual(c,'Package: x\nVersion: 3\nSection: libs')
        packages(raw,row,[c],{h:[0]})
        with self.assertRaises(ValueError):
            packages(raw,row,[c.replace('3','4')],{h:[0]})

    def test_resolver_output(self):
        test='BEGIN bookworm-case genericcloud\nliba:amd64=1:2\nCOUNTS 1 0 0 1\nDONE bookworm-case genericcloud\nCOMPLETE\n'
        self.assertEqual(parse(test),{'bookworm-case':{'genericcloud':{'liba':'1:2'}}})
        with self.assertRaises(AssertionError):
            parse(test.replace('COUNTS 1 0 0','COUNTS 1 0 1'))
        with self.assertRaises(AssertionError):
            parse(test.replace('COMPLETE',''))
        with self.assertRaises(ValueError):
            parse(test.replace('COUNTS','noise\nCOUNTS'))
        new='EXPANDED\n'+test.replace('liba','NEW liba').replace('1 0 0','0 1 0')
        self.assertEqual(parse(new),parse(test))

if __name__=='__main__':
    unittest.main()

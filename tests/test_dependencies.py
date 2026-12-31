from src.dependencies import atoms,control,graph,reach
import unittest

class DeclarationTests(unittest.TestCase):
    def test_alternatives_and_cycles(self):
        cards=[
          'Package: test-a\nVersion: 1\nDepends: test-b:any (>= 2) | old-b, library-x\nSource: test (1.0)\n',
          'Package: test-b\nVersion: 1\nPre-Depends: test-a\n',
          'Package: shim\nVersion: 2\nProvides: library-x (= 1), alt\n',
          'Package: consumer\nVersion: 4\nDepends: test-a\n']
        pts={p[0]:r for p,r in map(control,cards)}
        f,r=graph(pts)
        self.assertEqual(reach({'test-a'},f),{'test-a','test-b','shim'})
        self.assertEqual(reach({'test-a'},r),{'test-a','test-b','consumer'})
        self.assertEqual(pts['test-a'][0],'test')
        self.assertEqual(atoms('libc6:amd64, libstdc++6 (>= 12) | bin-2.0'),
                         {'libc6','libstdc++6','bin-2.0'})

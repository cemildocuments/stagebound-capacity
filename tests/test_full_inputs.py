"""Small integrity checks for the distinct, unabridged resolver controls."""
import unittest
from hashlib import sha256
from src.full_inputs import compare, configurations, fingerprint


def frame(*rows):
    """Rows are triples (date, original digest, projected state)."""
    return {'days': [[day, '', '', digest, 0, state] for day, digest, state in rows]}


class FullInputs(unittest.TestCase):
    def setUp(self):
        self.db = dict(base=frame(('d', 'b', 'base')),
                       security=frame(('d', 's', 'u'), ('e', 't', 'u'), ('f', 's', 'u')))
        self.plan = {'server': {'foo': '1'}, 'minimal': {}}
        self.projected = {'jammy-u-_': self.plan}
        self.hashes = {name: fingerprint(plan) for name, plan in self.plan.items()}
        self.obs = dict(indexes={'b': 'B', 's': 'S', 't': 'T', 'a': 'A'},
                        plans={'jammy.security': [['S', '_', 'B', self.hashes],
                                                   ['T', '_', 'B', self.hashes]]})
        self.seen = {}

    def verify(self):
        return compare('jammy', 'security', self.db, self.projected, self.obs, self.seen)

    def test_hash_format(self):
        expected = sha256(b'{"a": "2:3", "b": "1"}').hexdigest()
        self.assertEqual(fingerprint({'b': '1', 'a': '2:3'}), expected)

    def test_collapsed_projection_and_repeated_day(self):
        self.assertEqual(self.verify(), dict(full_states=2, full_simulations=4, full_matches=4))

    def test_repeated_input(self):
        rows = self.obs['plans']['jammy.security']
        rows.append(rows[0])
        with self.assertRaisesRegex(ValueError, 'Repeated or unknown'):
            self.verify()

    def test_unknown_input(self):
        self.obs['plans']['jammy.security'][0][1] = 'U'
        with self.assertRaisesRegex(ValueError, 'Repeated or unknown'):
            self.verify()

    def test_missing_observation(self):
        self.obs['plans']['jammy.security'].pop()
        with self.assertRaisesRegex(ValueError, 'Missing'):
            self.verify()

    def test_profile_mismatch(self):
        self.hashes.pop('server')
        with self.assertRaisesRegex(ValueError, 'profile'):
            self.verify()

    def test_changed_plan(self):
        self.plan['server']['foo'] = '2'
        with self.assertRaisesRegex(ValueError, 'differs'):
            self.verify()

    def test_inconsistent_projection(self):
        self.obs['indexes']['a'] = 'S'
        self.db['security'] = frame(('d', 's', 'u'), ('e', 'a', 'v'))
        with self.assertRaisesRegex(ValueError, 'incompatible'):
            self.verify()

    def test_timing_reuses_full_inputs(self):
        self.verify()
        self.db['security'] = frame(('d', 's', 'u'), ('e', 'a', 'v'))
        self.obs['plans']['jammy.timing'] = [['A', '_', 'B', self.hashes]]
        result = compare('jammy', 'timing', self.db, {'jammy-v-_': self.plan},
                         self.obs, self.seen)
        self.assertEqual(result['full_states'], 1)
        self.assertEqual(result['full_matches'], 2)

    def test_debian_base_is_time_varying(self):
        db = dict(base=frame(('d', 'b', 'base'), ('e', 'a', 'next')),
                  security=frame(('d', 's', 'u'), ('e', 's', 'u')))
        self.assertEqual(configurations('trixie', db, self.obs['indexes']),
                         {('S', '_', 'B'): 'trixie-u-base', ('S', '_', 'A'): 'trixie-u-next'})

    def test_updates_use_matching_date(self):
        self.db['updates'] = frame(('d', 'a', 'r'), ('e', 'a', 'r'), ('f', 'a', 'r'))
        self.assertEqual(configurations('focal', self.db, self.obs['indexes']),
                         {('S', 'A', 'B'): 'focal-u-r', ('T', 'A', 'B'): 'focal-u-r'})


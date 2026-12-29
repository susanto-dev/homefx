"""In-memory offline copies use synthetic byte sequences only."""
from dataclasses import replace
from hashlib import sha256
from unittest import TestCase

from test_native_playback import MOVIE, EPISODE
from tools.native_playback import _check_fixture
from tools.offline_download import DownloadStore, PrivateStorage, MAX_CHUNK, MAX_CHUNKS, MAX_QUOTA, MAX_TITLES


DATA = b'invented placeholder'
DIGEST = sha256(DATA).hexdigest()


class OfflineDownloadTests(TestCase):
    def setUp(self):
        self.owner = self.current = object()
        self.rights = object()
        self.allowed = True
        self.stopped = False
        self.storage = PrivateStorage(2 * len(DATA))
        self.store = self.open()
        self.assertTrue(self.store.bind('synthetic-a', 4))

    def open(self):
        return DownloadStore(self.storage, self.owner, lambda: self.current)

    def save(self, identity=MOVIE, **changes):
        opts = dict(size=len(DATA), digest=DIGEST, chunks=[DATA[:5], DATA[5:]],
                    offline_grant=lambda: self.allowed, cancelled=lambda: self.stopped,
                    rights_key=self.rights)
        return self.store.save(identity, **dict(opts, **changes))

    def fixture(self, identity=MOVIE, **changes):
        opts = dict(offline_grant=lambda: self.allowed, rights_key=self.rights)
        return self.store.fixture(identity, **dict(opts, **changes))

    def titles(self):
        return self.store.titles(offline_grant=lambda *_: self.allowed)

    def remove(self, version, requested=True):
        return self.store.remove(MOVIE, requested=requested, expected_fixture=version, rights_key=self.rights)

    def test_reopen_preserves_detached_titles_and_exact_version_under_same_profile(self):
        self.assertEqual(self.save(), 'saved')
        version = self.fixture()
        _check_fixture(version)
        self.assertEqual(self.save(EPISODE, episode_id=101, rights_key=object()), 'saved')
        self.store = self.open()
        self.assertIsNone(self.titles())
        self.assertTrue(self.store.bind('synthetic-a', 4))
        self.assertEqual(self.fixture(), version)
        items = self.titles()
        self.assertEqual(items, (MOVIE, EPISODE))
        items[0].clear()
        self.assertEqual(self.store.titles(offline_grant=lambda _, ident, key: key is self.rights), (MOVIE,))
        self.assertEqual(self.titles(), (MOVIE, EPISODE))

    def test_profile_generation_and_epoch_cannot_rebind_existing_storage(self):
        self.assertEqual(self.save(), 'saved')
        for account, generation in (('synthetic-b', 4), ('synthetic-a', True), ('synthetic-a', 5)):
            other = self.open()
            self.assertFalse(other.bind(account, generation))
            self.assertIsNone(other.titles(offline_grant=lambda *_: True))
        self.current = object()
        self.assertIsNone(self.fixture())
        self.assertIsNone(self.titles())
        self.assertFalse(DownloadStore(self.storage, self.current, lambda: self.current).bind('synthetic-a', 4))

    def test_incomplete_corrupt_excess_or_unbounded_input_never_publishes(self):
        def fail():
            yield DATA
            raise RuntimeError('private')
        for opts in (dict(size=True), dict(chunks=[DATA[:-1]]), dict(chunks=[DATA + b'!']),
                     dict(chunks=[b'', DATA]), dict(chunks=[bytearray(DATA)]),
                     dict(digest='0' * 64), dict(digest=DIGEST.upper()), dict(chunks=fail()),
                     dict(offline_grant=lambda: 1), dict(cancelled=lambda: 0)):
            self.assertEqual(self.save(**opts), 'unavailable')
            self.assertEqual(self.titles(), ())
        self.storage = PrivateStorage(MAX_QUOTA)
        self.store = self.open()
        self.assertTrue(self.store.bind('synthetic-a', 4))
        for chunks in ([b'x'] * (MAX_CHUNKS + 1), [b'x' * (MAX_CHUNK + 1)]):
            data = b''.join(chunks)
            self.assertEqual(self.save(chunks=chunks, size=len(data), digest=sha256(data).hexdigest()), 'unavailable')
        self.assertEqual(self.save(), 'saved')

    def test_revocation_cancellation_or_replacement_during_stream_stops_before_next_chunk(self):
        for name, value, status in (('allowed', False, 'unavailable'), ('stopped', True, 'cancelled'),
                                     ('current', object(), 'unavailable')):
            observed = []
            saved = getattr(self, name)

            def revoke():
                setattr(self, name, value)
                yield DATA[:4]
                observed.append('retried')
                yield DATA[4:]

            self.assertEqual(self.save(chunks=revoke()), status)
            setattr(self, name, saved)
            self.assertEqual(observed, [])
            self.assertEqual(self.titles(), ())

    def test_profile_switch_during_chunk_does_not_query_new_profiles_grants(self):
        probes = []

        def grant():
            probes.append(self.current)
            return True

        def switch():
            self.current = object()
            yield DATA

        self.assertEqual(self.save(chunks=switch(), offline_grant=grant), 'unavailable')
        self.assertTrue(probes)
        self.assertEqual(set(probes), {self.owner})

    def test_stream_exhaustion_can_revoke_grant_even_after_last_chunk(self):
        def withdraw():
            yield DATA
            self.allowed = False
        self.assertEqual(self.save(chunks=withdraw()), 'unavailable')
        self.allowed = True
        self.assertEqual(self.titles(), ())

    def test_shared_reservation_prevents_partial_visibility_and_nested_mutations(self):
        other = self.open()
        self.assertTrue(other.bind('synthetic-a', 4))
        nested = []

        def inspect():
            yield DATA[:1]
            nested.append(other.titles(offline_grant=lambda *_: True))
            nested.append(self.save())
            nested.append(self.remove('unconfirmed'))
            yield DATA[1:]

        self.assertEqual(self.save(chunks=inspect()), 'saved')
        self.assertEqual(nested, [None, 'busy', 'busy'])
        self.assertEqual(self.titles(), (MOVIE,))

    def test_quota_and_duplicate_refusal_never_start_transfer(self):
        observed = []

        def unused():
            observed.append(True)
            yield DATA

        self.assertEqual(self.save(), 'saved')
        self.assertEqual(self.save(chunks=unused()), 'exists')
        self.assertEqual(self.save(EPISODE, episode_id=42), 'saved')
        self.assertEqual(self.save(dict(MOVIE, trakt_id=2), chunks=unused()), 'quota')
        self.assertEqual(observed, [])
        self.assertEqual(self.remove(self.fixture()), 'removed')
        self.assertEqual(self.save(dict(MOVIE, trakt_id=2)), 'saved')

    def test_capacity_is_bounded_even_with_tiny_copies(self):
        for quota in (0, True, MAX_QUOTA + 1):
            with self.assertRaises(ValueError):
                PrivateStorage(quota)
        self.storage = PrivateStorage(MAX_QUOTA)
        self.store = self.open()
        self.assertTrue(self.store.bind('synthetic-a', 4))
        for ident in range(1, MAX_TITLES + 1):
            self.assertEqual(self.save(dict(MOVIE, trakt_id=ident), rights_key=object()), 'saved')
        self.assertEqual(self.save(dict(MOVIE, trakt_id=MAX_TITLES + 1)), 'quota')

    def test_episodes_require_stable_ids_beyond_coordinates(self):
        self.assertEqual(self.save(EPISODE), 'unavailable')
        self.assertEqual(self.save(EPISODE, episode_id=True), 'unavailable')
        self.assertEqual(self.save(MOVIE, episode_id=100), 'unavailable')
        self.assertEqual(self.save(EPISODE, episode_id=100), 'saved')
        self.assertEqual(self.save(EPISODE, episode_id=101), 'exists')
        self.assertEqual(self.save(dict(EPISODE, season=3), episode_id=100), 'exists')
        self.assertIsNone(self.fixture(EPISODE, episode_id=101))
        self.assertIsNotNone(self.fixture(EPISODE, episode_id=100))

    def test_reopened_copy_rechecks_bytes_and_grant_before_use(self):
        self.assertEqual(self.save(), 'saved')
        self.assertIsNone(self.fixture(rights_key=object()))
        self.assertIsNone(self.fixture(offline_grant=None))
        key, entry = next(iter(self.storage._copies.items()))
        for data in (DATA[:-1], b'?' * len(DATA)):
            self.storage._copies[key] = replace(entry, data=data)
            self.assertIsNone(self.fixture())

    def test_revoked_copy_can_be_deleted_but_replacement_needs_new_confirmation(self):
        self.assertEqual(self.save(), 'saved')
        old = self.fixture()
        self.allowed = False
        self.assertIsNone(self.fixture())
        self.assertEqual(self.titles(), ())
        self.assertEqual(self.store.version(MOVIE, rights_key=self.rights), old)
        self.assertEqual(self.remove(old, requested=1), 'ignored')
        self.assertEqual(self.remove(old), 'removed')
        self.allowed = True
        self.assertEqual(self.save(), 'saved')
        self.assertNotEqual(self.fixture(), old)
        self.assertEqual(self.remove(old), 'unavailable')
        self.assertEqual(self.titles(), (MOVIE,))

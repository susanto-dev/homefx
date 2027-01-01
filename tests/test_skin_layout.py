"""Profile-scoped offline layout round trips without persisting playlist metadata."""
from dataclasses import replace
import json
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_layout
from tools.skin_home import HomeRows
from tools.skin_layout import encode_layout, restore_layout
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title


NAMESPACE = 'sample/α:profile'
SCOPE = ('viewer', 3)


class LayoutTests(TestCase):
    def setUp(self):
        self.probe = Mock(return_value=SCOPE)
        title = Title('movie', 57, 'Private sample')
        self.entries = [Playlist(1, 'Sunday picks', 'viewer', True, (title,)),
                        Playlist(2, 'Cinema', 'friend', False, (title,)),
                        Playlist(3, 'Travel', 'viewer', False, (title,))]
        self.catalogue = self.snapshot(self.entries)
        self.rows = HomeRows(self.catalogue)
        for row in self.entries:
            self.rows.pin(row.id)
        self.rows.move(3, 0)
        self.rows.hide(1)
        self.data = encode_layout(self.rows, NAMESPACE)

    def snapshot(self, entries):
        return PlaylistCatalogue(*SCOPE, entries, self.probe)

    def test_round_trip_keeps_order_and_hidden_flags_but_reloads_names(self):
        self.assertEqual([visible for _, visible in self.data], [True, False, True])
        for key, _ in self.data:
            self.assertRegex(key, '^[0-9a-f]{64}$')
        encoded = json.dumps(self.data)
        self.assertNotRegex(encoded, 'viewer|friend|Sunday|Private|Cinema|Travel|profile')
        fresh = self.snapshot([replace(row, name='Renamed') for row in reversed(self.entries)])
        rows = restore_layout(fresh, NAMESPACE, json.loads(encoded))
        self.assertEqual([(row.id, visible) for row, visible in rows.settings()], [(3, True), (1, False), (2, True)])
        self.assertEqual([row.name for row in rows.home()], ['Renamed', 'Renamed'])
        self.assertEqual(encode_layout(rows, NAMESPACE), self.data)
        rows.pin(1)
        self.assertEqual(encode_layout(self.rows, NAMESPACE), self.data)

    def test_new_namespace_and_changed_identity_or_visibility_require_fresh_pins(self):
        self.assertEqual(restore_layout(self.catalogue, 'other', self.data).settings(), ())
        private, public, owned = self.entries
        fresh = self.snapshot([replace(private, private=False), replace(public, creator='other'),
                               replace(owned, private=True)])
        self.assertEqual(restore_layout(fresh, NAMESPACE, self.data).settings(), ())
        gone = self.snapshot([public])
        self.assertEqual(restore_layout(gone, NAMESPACE, self.data).settings(), ((gone.get(2), True),))

    def test_creator_and_id_boundaries_are_unambiguous(self):
        prior = self.snapshot([Playlist(23, 'A', 'friend1', False, ())])
        rows = HomeRows(prior)
        rows.pin(23)
        fresh = self.snapshot([Playlist(123, 'A', 'friend', False, ())])
        self.assertEqual(restore_layout(fresh, NAMESPACE, encode_layout(rows, NAMESPACE)).settings(), ())

    def test_existing_keys_with_escaped_namespace_and_large_id_round_trip(self):
        namespace = 'sample/"α\\\n'
        data = [['27c944ee486b6e123f8cb33fdfb7e4c065afdac571f262ef1d162c8532cc2668', True],
                ['11d5b52c485b757db290229a43b6dde9020c217753fffd4d13e2ef085f975aef', False]]
        public = Playlist(2 ** 63 - 1, 'Updated', 'A_b-0', False, ())
        rows = restore_layout(self.snapshot([*self.entries, public]), namespace, data)
        self.assertEqual([(row.id, shown) for row, shown in rows.settings()], [(public.id, True), (1, False)])
        self.assertEqual(encode_layout(rows, namespace), data)

    def test_sparse_restore_stops_hashing_when_even_hidden_pins_are_matched(self):
        entries = [Playlist(i, 'Row', 'viewer', False, ()) for i in range(1, 101)]
        catalogue = self.snapshot(entries)
        rows = HomeRows(catalogue)
        for key in (3, 1, 2):
            rows.pin(key)
        rows.hide(3)
        pins = encode_layout(rows, NAMESPACE)
        for data, hashes in (([], 0), (pins, 3), (pins + [['0' * 64, True]], 100)):
            self.probe.reset_mock()
            with patch.object(skin_layout, 'sha256', wraps=skin_layout.sha256) as digest:
                restored = restore_layout(catalogue, NAMESPACE, data)
            self.assertEqual(self.probe.call_count, 2)
            self.assertEqual(digest.call_count, hashes)
            self.assertEqual(encode_layout(restored, NAMESPACE), pins if data else [])

    def test_validate_entire_payload_before_profile_probes(self):
        self.probe.reset_mock()
        key, flag = self.data[0]
        for bad in (None, {}, tuple(self.data), [None], [(key, flag)], [[key]], [[key, flag, 1]],
                    [[key, 1]], [[key, None]], [[key + '\n', flag]], [['A' * 64, flag]], [[1, flag]],
                    self.data + [[key, not flag]], [[f'{i:064x}', True] for i in range(101)]):
            with self.assertRaisesRegex(PlaylistError, '^invalid_layout$'):
                restore_layout(self.catalogue, NAMESPACE, bad)
        for bad in (None, '', True, '\ud800'):
            with self.assertRaises(PlaylistError):
                restore_layout(self.catalogue, bad, [])
            with self.assertRaises(PlaylistError):
                encode_layout(self.rows, bad)
        self.probe.assert_not_called()

    def test_account_replacement_during_restore_rejects_even_empty_layout(self):
        for data in (self.data, []):
            self.probe.side_effect = [SCOPE, ('replacement', 3)]
            with self.assertRaisesRegex(PlaylistError, '^stale$'):
                restore_layout(self.snapshot(self.entries), NAMESPACE, data)
        self.probe.side_effect = [('viewer', 4)]
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            encode_layout(self.rows, NAMESPACE)

    def test_snapshot_is_bounded_and_revocation_during_restore_drops_withdrawn_pin(self):
        catalogue = self.snapshot([Playlist(i, 'Sample', 'friend', False, ()) for i in range(1, 101)])
        rows = HomeRows(catalogue)
        for i in range(1, 101):
            rows.pin(i)
        data = encode_layout(rows, NAMESPACE)
        self.assertEqual(len(data), 100)
        self.probe.reset_mock()

        def revoke():
            if self.probe.call_count == 2:
                catalogue.revoke(1)
                data.clear()
            return SCOPE

        self.probe.side_effect = revoke
        with patch.object(skin_layout, 'sha256', wraps=skin_layout.sha256) as digest:
            restored = restore_layout(catalogue, NAMESPACE, data)
        self.assertEqual(digest.call_count, 100)
        self.assertEqual(self.probe.call_count, 2)
        self.assertEqual([row.id for row, _ in restored.settings()], list(range(2, 101)))

    def test_sparse_restore_visits_only_through_last_saved_key_unless_a_pin_disappears(self):
        visits = []

        class Metered(dict):
            def values(self):
                for entry in super().values():
                    visits.append(entry[0].id)
                    yield entry

        extra = [Playlist(i, 'Later', 'viewer', True, ()) for i in range(4, 101)]
        catalogue = self.snapshot(self.entries + extra)
        catalogue._rows = Metered(catalogue._rows)
        restored = restore_layout(catalogue, NAMESPACE, self.data)
        self.assertEqual(visits, [1, 2, 3])
        self.assertEqual(encode_layout(restored, NAMESPACE), self.data)
        visits.clear()
        catalogue.revoke(1)
        restored = restore_layout(catalogue, NAMESPACE, self.data)
        self.assertEqual(visits, list(range(2, 101)))
        self.assertEqual([row.id for row, _ in restored.settings()], [3, 2])

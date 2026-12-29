"""Offline mutable grants through the timed source menu, with no retry or fallback."""
from copy import copy
from unittest import TestCase
from unittest.mock import Mock

from tools.source_grants import SourceGrants
from tools.source_discovery import SourceDiscovery


MOVIE = dict(kind='movie', trakt_id=3)
LOCAL = '/homefx-rehearsal/sample.mkv'
MEDIA = 'https://media.example/demo.mp4'
CLOUD = 'cloud:synthetic'


def row(fixture):
    return dict(identity=MOVIE.copy(), generation=4, fixture=fixture, authorized=True)


class ReaderTests(TestCase):
    def setUp(self):
        self.title = MOVIE.copy()
        self.grants = SourceGrants(self.title, 4)
        self.player = Mock()
        self.player.play.return_value = None
        self.menu = SourceDiscovery(4, lambda: not self.grants.current(), lambda: 4, local_player=self.player)
        self.local = Mock(return_value=[row(LOCAL)])
        self.supplied = Mock(return_value=[row(MEDIA)])
        self.cloud = Mock(return_value=[row(CLOUD)])
        self.picker = Mock(return_value=0)
        self.external = Mock(return_value=[])

    def choose(self, scope=None):
        return self.menu.choose(self.title, scope=scope, picker=self.picker,
                                local=self.grants.wrap('local', self.local),
                                supplied=self.grants.wrap('supplied', self.supplied),
                                cloud=self.grants.wrap('cloud', self.cloud),
                                search=self.external, reviewed=True, configured=True, enabled=True)[0]

    def test_polling_does_not_reinvoke_readers_or_expose_fixtures(self):
        self.assertEqual(self.choose(), 'accepted')
        self.player.play.assert_called_once_with(item=LOCAL)
        self.assertTrue(self.grants.current())
        for reader in (self.local, self.supplied, self.cloud):
            reader.assert_called_once_with(MOVIE)
        self.external.assert_not_called()
        self.assertNotIn(LOCAL, repr((self.grants, self.picker.call_args)))
        with self.assertRaises(TypeError):
            copy(self.grants)

    def test_later_reader_withdraws_local_before_picker_and_stops_further_reads(self):
        def withdraw(_):
            self.local.return_value[0]['authorized'] = False
            return []

        self.supplied.side_effect = withdraw
        self.assertEqual(self.choose(), 'cancelled')
        self.cloud.assert_not_called()
        self.picker.assert_not_called()
        self.player.play.assert_not_called()
        self.external.assert_not_called()
        self.local.return_value[0]['authorized'] = True
        self.assertFalse(self.grants.current())

    def test_picker_changes_an_unselected_cloud_grant(self):
        def change(*_):
            self.cloud.return_value[0]['fixture'] = 'cloud:other'
            return 0

        self.picker.side_effect = change
        self.assertEqual(self.choose(), 'cancelled')
        self.player.play.assert_not_called()
        self.external.assert_not_called()

    def test_unknown_never_means_empty_and_does_not_hide_a_valid_choice(self):
        self.supplied.side_effect = RuntimeError('private')
        self.cloud.return_value = [dict(row(CLOUD), authorized=1)]
        self.assertEqual(self.choose(), 'accepted')
        self.picker.assert_called_once_with((('local', 'local', 0),), ('supplied', 'cloud'), True)
        self.external.assert_not_called()

    def test_known_empty_plus_unknown_cannot_trigger_automatic_search(self):
        self.local.return_value = []
        self.supplied.return_value = None
        self.cloud.return_value = ()
        self.picker.return_value = -1
        self.assertEqual(self.choose(), 'cancelled')
        self.picker.assert_called_once_with((), ('supplied',), True)
        self.external.assert_not_called()
        self.local.return_value.append(row(LOCAL))
        self.assertFalse(self.grants.current())

    def test_explicit_scope_does_not_consult_other_groups(self):
        self.local.return_value = []
        self.assertEqual(self.choose('local'), 'empty')
        self.local.assert_called_once_with(MOVIE)
        self.supplied.assert_not_called()
        self.cloud.assert_not_called()
        self.external.assert_not_called()

    def test_live_row_validation_checks_order_identity_and_strict_grant_types(self):
        for change in (lambda rows: rows.reverse(), lambda rows: rows[0].update(generation=4.0),
                       lambda rows: rows[0].update(authorized=1),
                       lambda rows: rows[0]['identity'].update(trakt_id=5)):
            grants = SourceGrants(MOVIE, 4)
            items = [row(MEDIA), row(CLOUD)]
            grants.wrap('supplied', lambda _: items)(MOVIE.copy())
            change(items)
            self.assertFalse(grants.current())

    def test_batch_cannot_be_reused_or_rebound_to_another_title(self):
        self.assertEqual(self.choose('local'), 'accepted')
        self.assertIsNone(self.grants.wrap('local', self.local)(MOVIE.copy()))
        self.local.assert_called_once()
        self.assertFalse(self.grants.current())
        other = SourceGrants(self.title, 4)
        self.title['trakt_id'] = 9
        self.assertFalse(other.current())
        self.assertIsNone(other.wrap('supplied', self.supplied)(MOVIE.copy()))
        self.supplied.assert_not_called()

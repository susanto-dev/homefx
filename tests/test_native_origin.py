"""Find a refreshed Continue row without relying on title text or its prior slot."""
import tempfile
import unittest
from unittest.mock import Mock

from tools.native_origin import ContinueOrigin
from test_continue_widget_library import FeedSession
from resources.lib.trakt_library import Library
from resources.lib.trakt_preferences import AccountPreferences


SOURCE = 'a' * 64
MOVIE = dict(kind='movie', trakt_id=11, playable=False, item_ref='b' * 64)
EPISODE = dict(kind='episode', trakt_id=11, playable=False, item_ref='c' * 64,
               season=2, episode=1, show_id=20, show_trakt_id=20)


def view(*rows, guard=lambda: None):
    return {'items': list(rows), 'guard': guard}


class ContinueOriginTests(unittest.TestCase):
    def test_reorder_uses_namespaced_identity_and_current_ref_only(self):
        row = dict(EPISODE, title='private', progress=30)
        origin = ContinueOrigin(SOURCE, view(row, MOVIE), 0)
        row.clear()
        origin.identity.clear()
        self.assertEqual(origin.identity, dict(kind='episode', show_trakt_id=20, season=2, episode=1))
        self.assertEqual(origin.locate(SOURCE, view(MOVIE, dict(EPISODE, title='renamed', progress=40))), 1)
        for private in (SOURCE, EPISODE['item_ref'], 'private'):
            self.assertNotIn(private, repr(origin))

    def test_reject_invalid_selection_and_ambiguous_view(self):
        for source, result, index in (
                (SOURCE.upper(), view(MOVIE), 0), (SOURCE, view(MOVIE), False),
                (SOURCE, view(MOVIE), -1), (SOURCE, view(MOVIE), 1),
                (SOURCE, view(dict(MOVIE, playable=0)), 0),
                (SOURCE, view(dict(MOVIE, item_ref='x' * 64)), 0),
                (SOURCE, view(dict(EPISODE, show_id=21)), 0),
                (SOURCE, view(dict(EPISODE, episode=True)), 0),
                (SOURCE, view(MOVIE, dict(EPISODE, item_ref=MOVIE['item_ref'])), 0),
                (SOURCE, view(EPISODE, dict(EPISODE, trakt_id=12, item_ref='d' * 64)), 0),
                (SOURCE, view(MOVIE, guard=Mock(side_effect=RuntimeError('private'))), 0)):
            with self.assertRaisesRegex(ValueError, '^invalid_continue_origin$'):
                ContinueOrigin(source, result, index)

    def test_no_fallback_for_stale_source_missing_duplicate_or_mismatched_row(self):
        origin = ContinueOrigin(SOURCE, view(EPISODE), 0)
        self.assertIsNone(origin.locate('e' * 64, view(EPISODE)))
        for fresh in (view(), view(MOVIE), view(EPISODE, EPISODE), view(dict(EPISODE, trakt_id=12)),
                      view(dict(EPISODE, episode=2)), view(dict(EPISODE, item_ref='d' * 64)),
                      view(dict(EPISODE, id='trakt:episode:12')), view(dict(EPISODE, playable=True))):
            self.assertIsNone(origin.locate(SOURCE, fresh))

    def test_guard_failure_or_reorder_during_lookup_discards_the_index(self):
        guard = Mock(return_value=None)
        origin = ContinueOrigin(SOURCE, view(MOVIE, guard=guard), 0)
        self.assertTrue(origin.valid())
        self.assertIsNone(origin.locate(SOURCE, view(MOVIE, guard=lambda: False)))
        fresh = view(MOVIE, EPISODE)
        fresh['guard'] = fresh['items'].reverse
        self.assertIsNone(origin.locate(SOURCE, fresh))
        guard.side_effect = RuntimeError('private')
        self.assertFalse(origin.valid())
        self.assertIsNone(origin.locate(SOURCE, view(MOVIE)))

    def test_final_check_must_approve_without_replacing_the_view(self):
        origin = ContinueOrigin(SOURCE, view(MOVIE), 0)
        fresh = view(MOVIE, EPISODE)
        self.assertIsNone(origin.locate(SOURCE, fresh, final_check=lambda: 1))
        self.assertEqual(origin.locate(SOURCE, fresh, final_check=lambda: True), 0)

        def reorder():
            fresh['items'].reverse()
            return True

        self.assertIsNone(origin.locate(SOURCE, fresh, final_check=reorder))

    def test_final_owner_probe_can_revoke_the_view_without_changing_its_rows(self):
        for change in ('original', 'refreshed', 'preferences'):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as profile:
                first, second = FeedSession(), FeedSession()
                preferences = AccountPreferences(profile)
                library = Library(first, preferences=preferences)
                source = library.widget_continue_sources()['items'][0]['ref']
                origin = ContinueOrigin(source, library.widget_continue(source), 0)
                fresh = Library(second, preferences=preferences).widget_continue(source)
                calls = list(first.calls), list(second.calls)
                self.assertEqual(origin.locate(source, fresh, final_check=lambda: True), 0)

                def invalidate():
                    if change == 'preferences':
                        preferences.clear_all()
                    elif change == 'original':
                        first.data_revision += 1
                    else:
                        second.data_revision += 1
                    return True

                self.assertIsNone(origin.locate(source, fresh, final_check=invalidate))
                self.assertEqual((first.calls, second.calls), calls)

"""Real selected-list episode projections backed only by synthetic fixture data."""
import unittest
from unittest.mock import Mock, patch

from widget_fixtures import WidgetDirectoryFixture
from tools.episode_origin import EpisodeOrigin
from resources.lib.trakt_auth import TokenSet
from resources.lib.trakt_client import Response
from resources.lib.trakt_views import _series_rows


class EpisodeOriginTests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        folder = self.library.widget_sources()['items'][0]['ref']
        show = self.library.widget_list(folder)['items'][1]['item_ref']
        self.source = folder, show, 1, 'all'
        self.episodes = [{'season': 1, 'number': i, 'ids': {'trakt': 100 + i},
                          'title': 'Same title', 'first_aired': f'2020-01-0{i}T00:00:00Z'}
                         for i in range(1, 4)]
        self.watched = set()
        self.pauses = []
        self.intercept = self.respond
        self.view = self.reopen().widget_episodes(*self.source)

    def respond(self, path):
        if path == '/shows/20/seasons/1?extended=full':
            return Response(200, body=self.episodes)
        if path.startswith('/shows/20/progress/watched?'):
            rows = [{'number': i, 'completed': i in self.watched} for i in range(1, 4)]
            return Response(200, body={'seasons': [{'number': 1, 'episodes': rows}]})
        if path.startswith('/sync/playback?'):
            return Response(200, body=self.pauses)
        return None

    def test_filtered_reorder_and_removal_do_not_reuse_a_slot(self):
        source = (*self.source[:3], 'aired_unwatched')
        first = self.reopen().widget_episodes(*source)
        origin = EpisodeOrigin(source, first, 2)
        self.assertEqual(origin.identity, dict(kind='episode', show_trakt_id=20, season=1, episode=1))
        self.pauses.append(dict(type='episode', show={'ids': {'trakt': 20}}, episode=self.episodes[0],
                                progress=21, paused_at='2020-01-05T12:00:00Z'))
        fresh = self.reopen().widget_episodes(*source)
        self.calls.clear()
        self.assertEqual(origin.locate(source, fresh, final_check=lambda: True), 0)
        self.assertFalse(self.calls)
        self.watched.add(1)
        self.assertIsNone(origin.locate(source, self.reopen().widget_episodes(*source)))

    def test_watched_state_changes_in_all_and_coordinates_stay_bound(self):
        origin = EpisodeOrigin(self.source, self.view, 1)
        origin.identity.clear()
        self.watched.add(2)
        self.episodes[1]['title'] = 'Changed'
        self.assertEqual(origin.locate(self.source, self.reopen().widget_episodes(*self.source)), 1)
        self.episodes[1]['ids']['trakt'] = 301
        self.assertIsNone(origin.locate(self.source, self.reopen().widget_episodes(*self.source)))
        for ref in self.source[:2]:
            self.assertNotIn(ref, repr(origin))

    def test_source_scope_and_untrusted_filter_are_not_interchangeable(self):
        origin = EpisodeOrigin(self.source, self.view, 0)
        ref, item, season, mode = self.source
        for source in (('f' * 64, item, season, mode), (ref, 'e' * 64, season, mode),
                       (ref, item, 2, mode), (ref, item, 1, 'aired_unwatched')):
            self.assertIsNone(origin.locate(source, self.view))
        for bad in (list(self.source), (ref, item, True, mode), (ref, item, 1, 'unknown'),
                    (ref, 'invalid', 1, mode), (ref, item, 1000, mode)):
            with self.assertRaisesRegex(ValueError, '^invalid_episode_origin$'):
                EpisodeOrigin(bad, self.view, 0)
            self.assertIsNone(origin.locate(bad, self.view))

    def test_ambiguous_season_changed_parent_and_filter_mismatch(self):
        source = (*self.source[:3], 'aired_unwatched')
        view = self.reopen().widget_episodes(*source)
        origin = EpisodeOrigin(source, view, 1)
        first, second, third = view['items']
        for change in (dict(episode=first['episode']), dict(season=False), dict(show_id=21),
                       dict(show_trakt_id=21), dict(show_id=21, show_trakt_id=21),
                       dict(trakt_id=first['trakt_id'], id=first['id']), dict(id='trakt:episode:999'),
                       dict(episode=True), dict(kind='movie'), dict(playable=True),
                       dict(watched=True), dict(release_status='upcoming', aired_unwatched=False)):
            modified = dict(view, items=[first, dict(second, **change), third])
            with self.assertRaisesRegex(ValueError, '^invalid_episode_origin$'):
                EpisodeOrigin(source, modified, 1)
            self.assertIsNone(origin.locate(source, modified))

    def test_full_season_indexes_once_per_refresh_and_keeps_both_guard_rounds(self):
        items = [dict(self.view['items'][0], episode=i, trakt_id=i, id=f'trakt:episode:{i}')
                 for i in range(1, 5001)]
        original, fresh, owner = Mock(return_value=None), Mock(return_value=None), Mock(return_value=True)
        view = dict(items=items, unsupported_count=0, guard=original)
        origin = EpisodeOrigin(self.source, view, 4999)
        original.reset_mock()
        items.reverse()
        with patch('tools.episode_origin._series_rows', wraps=_series_rows) as validate:
            self.assertEqual(origin.locate(self.source, dict(view, guard=fresh), final_check=owner), 0)
        validate.assert_called_once()
        # Only the trusted original reader runs again after the last owner check.
        self.assertEqual((original.call_count, fresh.call_count, owner.call_count), (3, 2, 2))

    def test_final_probe_revalidates_every_episode_and_allows_consistent_progress(self):
        class Alias(str):
            pass

        origin = EpisodeOrigin(self.source, self.view, 0)
        row = self.view['items'][-1]
        changes = [dict(episode=float(row['episode'])), dict(season=True), dict(show_id=20.0),
                   dict(trakt_id=float(row['trakt_id'])), dict(show_trakt_id=20.0),
                   dict(watched=0, aired_unwatched=False), dict(release_status='later', aired_unwatched=False),
                   dict(kind=Alias('episode')), dict(episode=self.view['items'][0]['episode']),
                   dict(id='trakt:episode:999'), dict(playable=0), dict(watched=True)]
        progress = dict(watched=True, aired_unwatched=False, title='Updated')
        filtered = (*self.source[:3], 'aired_unwatched')
        for source, change, expected in ([(self.source, change, None) for change in changes]
                                         + [(self.source, progress, 0), (filtered, progress, None)]):
            with self.subTest(change=change, source=source[-1]):
                fresh = dict(self.view, items=[item.copy() for item in self.view['items']])

                def check():
                    if owner.call_count == 2:
                        fresh['items'][-1].update(change)
                    return True

                owner = Mock(side_effect=check)
                selection = origin if source == self.source else EpisodeOrigin(source, self.view, 0)
                self.assertEqual(selection.locate(source, fresh, final_check=owner), expected)
                self.assertEqual(owner.call_count, 2)

    def test_replaced_login_revokes_original_view(self):
        origin = EpisodeOrigin(self.source, self.view, 1)
        self.store.install(TokenSet('synthetic-b', 'synthetic-refresh-b', 10000))
        self.assertFalse(origin.valid())
        self.assertIsNone(origin.locate(self.source, self.view))

    def test_reentry_ownership_loss_and_reselection(self):
        origin = EpisodeOrigin(self.source, self.view, 1)
        fresh = self.reopen().widget_episodes(*self.source)
        self.assertIsNone(origin.locate(self.source, fresh, final_check=Mock(side_effect=[True, False])))
        nested = []

        def withdraw():
            nested.append(origin.locate(self.source, fresh))
            self.reopen().select_lists([])
            return True

        self.assertIsNone(origin.locate(self.source, fresh, final_check=withdraw))
        self.assertEqual(nested, [None])
        self.assertFalse(origin.valid())

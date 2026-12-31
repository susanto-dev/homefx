"""Bound local work when reopening a full synthetic Continue Watching view."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import native_origin
from tools.benchmark_continue_search import _fixture
from test_continue_widget_library import FeedSession
from test_native_origin import EPISODE, MOVIE, SOURCE, view
from resources.lib.trakt_library import Library
from resources.lib.trakt_preferences import AccountPreferences


def full_feed():
    session = FeedSession()
    pauses, movies, shows, episodes = _fixture(50)
    session.responses['paused',] = pauses
    for movie in movies.values():
        session.responses['movie_details', movie['ids']['trakt']] = movie
    for path, progress in shows.items():
        show = int(path.split('/')[2])
        session.responses['show_progress', show, False] = dict(show_id=show, progress=progress)
    for path, episode in episodes.items():
        show = int(path.split('/')[2])
        session.responses['episode_details', show, episode['season'], episode['number']] = dict(
            show_id=show, episode=episode)
    return session


class ContinueCostTests(TestCase):
    def test_full_reopen_revalidates_each_snapshot_once_with_no_extra_session_reads(self):
        profile = self.enterContext(TemporaryDirectory())
        original, current = full_feed(), full_feed()
        library = Library(original, preferences=AccountPreferences(profile))
        source = library.widget_continue_sources()['items'][0]['ref']
        first = library.widget_continue(source)
        self.assertEqual(len(first['items']), 50)
        self.assertEqual(first['items'][0]['kind'], 'episode')
        first['guard'] = Mock(wraps=first['guard'])
        with patch.object(native_origin, '_metadata', wraps=native_origin._metadata) as validate:
            origin = native_origin.ContinueOrigin(source, first, 0)
            self.assertEqual(validate.call_count, 50)
        first['guard'].assert_called_once_with()
        current.responses['paused',][-1]['paused_at'] = '2019-12-31T23:59:59Z'
        fresh = Library(current, preferences=AccountPreferences(profile)).widget_continue(source)
        self.assertEqual(fresh['items'][-1]['item_ref'], first['items'][0]['item_ref'])
        fresh['guard'] = Mock(wraps=fresh['guard'])
        reads = list(original.calls), list(current.calls)
        owner = Mock(return_value=True)
        with patch.object(native_origin, '_metadata', wraps=native_origin._metadata) as validate:
            self.assertEqual(origin.locate(source, fresh, final_check=owner), 49)
            self.assertEqual(validate.call_count, 50)
        self.assertEqual((first['guard'].call_count, fresh['guard'].call_count, owner.call_count), (3, 2, 2))
        self.assertEqual((original.calls, current.calls), reads)

    def test_unselected_episode_changes_during_either_ownership_probe_veto_return(self):
        origin = native_origin.ContinueOrigin(SOURCE, view(MOVIE), 0)
        for step in (1, 2):
            for changes in (dict(episode=True), dict(season=2.0), dict(show_id=20.0),
                            dict(show_trakt_id=20.0), dict(trakt_id=11.0), dict(playable=0),
                            dict(item_ref=MOVIE['item_ref']), dict(id='trakt:episode:10'),
                            dict(show_id=19, show_trakt_id=19), dict(episode=2)):
                with self.subTest(step=step, changes=changes):
                    episode = dict(EPISODE)
                    fresh = view(MOVIE, episode)

                    def mutate():
                        if owner.call_count == step:
                            episode.update(changes)
                        return True

                    owner = Mock(side_effect=mutate)
                    self.assertIsNone(origin.locate(SOURCE, fresh, final_check=owner))
                    self.assertEqual(owner.call_count, step)

    def test_renamed_or_recreated_rows_keep_focus_but_shrinking_feed_loses_it(self):
        fresh = view(dict(MOVIE), dict(EPISODE))

        def rename():
            fresh['items'] = [dict(row, title='Updated', progress=50) for row in fresh['items']]

        fresh['guard'] = rename
        origin = native_origin.ContinueOrigin(SOURCE, fresh, 1)
        self.assertEqual(origin.locate(SOURCE, fresh), 1)

        def shrink():
            fresh['items'].pop(0)
            return True

        self.assertIsNone(origin.locate(SOURCE, fresh, final_check=shrink))

"""Season folders preserve all join checks without retaining every tile."""
from copy import deepcopy
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
import tracemalloc
from unittest import TestCase
from unittest.mock import patch

from test_feed_series import FeedSeriesSession
from resources.lib import trakt_views as views
from resources.lib.trakt_auth import AuthError
from resources.lib.trakt_client import ApiError, ListRef
from resources.lib.trakt_library import Library
from resources.lib.trakt_preferences import AccountPreferences


NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)


def snapshots(seasons, size):
    episodes = [dict(season=s, number=n, ids=dict(trakt=1000 * s + n),
                     title=f'Synthetic {s}/{n}', first_aired='2020-01-01T00:00:00Z')
                for s in range(seasons, 0, -1) for n in range(size, 0, -1)]
    history = [dict(number=s, episodes=[dict(number=n, completed=n <= 2) for n in range(1, size + 1)])
               for s in range(1, seasons + 1)]
    return dict(show_id=20, episodes=episodes), dict(show_id=20, progress=dict(seasons=history))


class SeasonSummaryTests(TestCase):
    def test_unsorted_rows_unknowns_and_pauses_match_full_projection(self):
        metadata, history = snapshots(2, 4)
        metadata['episodes'][0].update(first_aired=None, title=None)
        metadata['episodes'][1].update(first_aired='2030-01-01T00:00:00Z')
        history['progress']['seasons'][1]['episodes'].pop()
        paused = [dict(type='episode', show=dict(ids=dict(trakt=20)), episode=metadata['episodes'][-2],
                       progress=50, paused_at='2026-12-01T00:00:00Z')]
        before = deepcopy((metadata, history, paused))
        full = views.episodes(metadata, history, paused, NOW)
        counts = views.episodes(metadata, history, paused, NOW, _summaries=True)
        self.assertEqual(counts, views.season_summaries(full))
        self.assertEqual(counts[1], dict(season=2, total=4, watched=2, unwatched=1,
                                         unknown_watched=1, aired_unwatched=0, upcoming=1, unknown_date=1))
        self.assertEqual((metadata, history, paused), before)

    def test_late_invalid_episode_or_pause_rejects_all_counts(self):
        for change, error in ((dict(ids=dict(trakt=2003)), 'duplicate_metadata'),
                              (dict(number=2), 'duplicate_metadata'), (dict(title=4), 'invalid_metadata'),
                              (dict(), 'mismatched_show')):
            metadata, history = snapshots(2, 3)
            metadata['episodes'][-1].update(change)
            paused = [] if change else [
                dict(type='episode', show=dict(ids=dict(trakt=20)), progress=20,
                     episode=dict(ids=dict(trakt=1001), season=2, number=5), paused_at='2026-12-01T00:00:00Z')]
            for compact in (True, False):
                with self.subTest(change=change, compact=compact), self.assertRaisesRegex(ApiError, error):
                    views.episodes(metadata, history, paused, NOW, _summaries=compact)

    def test_at_series_limit_peak_allocations_fall_and_counts_match(self):
        metadata, history = snapshots(50, 100)
        if tracemalloc.is_tracing():
            self.skipTest('Keep an external memory trace intact')

        def peak(compact):
            tracemalloc.start()
            try:
                rows = views.episodes(metadata, history, [], NOW, _summaries=compact)
                counts = rows if compact else views.season_summaries(rows)
                return counts, tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()

        compact, reduced = peak(True)
        full, baseline = peak(False)
        self.assertEqual(compact, full)
        self.assertEqual(sum(row['total'] for row in full), 5000)
        self.assertLess(reduced, baseline)

    def test_selected_list_rechecks_access_after_the_final_count(self):
        with TemporaryDirectory() as profile:
            prefs = AccountPreferences(profile)
            prefs.save('synthetic-a', ['trakt-list:1'])
            session = FeedSeriesSession()
            metadata, history = snapshots(1, 3)
            session.responses = {
                ('lists',): [ListRef(1, 'me', 'Synthetic', True)],
                ('list_items', 'me', 1): [dict(type='show', show=dict(title='Synthetic', ids=dict(trakt=20)))],
                ('show_seasons', 20): dict(show_id=20, seasons=[dict(number=1, ids=dict(trakt=201), episode_count=3)]),
                ('season_episodes', 20, 1): metadata, ('show_progress', 20, False): history, ('paused',): []}
            library = Library(session, preferences=prefs)
            ref = library.widget_sources()['items'][0]['ref']
            item = library.widget_list(ref)['items'][0]['item_ref']
            count = views._count_season

            def withdraw(seasons, number, row):
                count(seasons, number, row)
                if seasons[number]['total'] == 3:
                    prefs.save('synthetic-a', [])

            with patch.object(views, '_count_season', withdraw), self.assertRaisesRegex(AuthError, 'preferences_changed'):
                library.widget_seasons(ref, item)
            self.assertEqual(session.calls[-2:], [('show_progress', 20, False), ('paused',)])

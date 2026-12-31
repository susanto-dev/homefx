"""Confirm an aired episode by its optional name without needing a title query."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_episode_find as episodes
from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE
from tools import skin_episodes
from tools.skin_episodes import SeriesSnapshot, trakt_views


class EpisodeTitleTests(TestCase):
    def setUp(self):
        self.flow = episodes.EpisodeFindTests()
        self.flow.setUp()
        self.case = self.flow.case

    def snapshot(self, rows):
        return SeriesSnapshot(*self.case.scope, NOW, rows)

    def test_home_compact_final_menu_adds_ten_names_without_more_series_reads(self):
        rows = [dict(aired(2, i), title=f'Chapter {i}') for i in range(5000, 0, -1)]
        rows[0]['title'] = 'Finale [Part $2]'
        with patch.object(trakt_views, '_regular_progress', wraps=trakt_views._regular_progress) as scan:
            self.assertTrue(self.case.index.publish(self.snapshot(rows)))
            rows[0].clear()
            for show in (False, True):
                self.case.series.reset_mock()
                last = Mock(side_effect=lambda labels: len(labels) - 1)
                with patch.object(skin_episodes, '_plain', wraps=skin_episodes._plain) as format_name:
                    self.assertTrue(self.case.home.choose_episode(self.case.panel, self.case.series, last,
                                                                  range_picker=last, compact=True, show_titles=show))
                self.assertEqual(format_name.call_count, 10 if show else 0)
                menus = [call.args[0] for call in last.call_args_list]
                self.assertEqual([len(menu) for menu in menus], [5, 10, 10, 10])
                self.assertEqual(menus[-1][-1], 'S2E5000 · Unwatched' + (' · Finale (Part ＄2)' if show else ''))
                self.assertEqual(self.case.series.call_count, 5)
            scan.assert_called_once()
        self.assertEqual(self.case.home.refresh_details(self.case.panel).episode, 'S2E5000')
        self.assertFalse(self.case.source.recorded)

    def test_search_exact_number_confirms_one_name_then_dispatches_only_the_identity(self):
        rows = [dict(aired(2, i, True), title='Orbit') for i in range(5000, 0, -1)]
        self.assertTrue(self.case.index.publish(self.snapshot(rows)))
        with patch.object(skin_episodes, '_plain', wraps=skin_episodes._plain) as format_name:
            self.assertTrue(self.flow.choose(None, episode_key=(2, 4999), show_titles=True))
            format_name.assert_called_once_with('Orbit')
        self.flow.picker.assert_called_once_with(('S2E4999 · Watched · Orbit',))
        self.flow.range.assert_not_called()
        self.assertEqual(self.case.series.call_count, 2)
        self.assertFalse(self.case.source.recorded)
        self.assertEqual(self.flow.request(), 'accepted')
        self.flow.local.assert_called_once_with(dict(EPISODE, episode=4999))
        callbacks = self.case.source.local_callbacks
        callbacks.callback('onPlayBackStopped')()
        self.assertEqual(self.flow.remote.take_focus(callbacks), self.flow.result)

    def test_missing_or_untrusted_name_keeps_number_and_watch_state(self):
        rows = [aired(2, 1), dict(aired(2, 2, True), title='Unknown', title_unknown=True),
                dict(aired(2, 3), title='Secret\n'), dict(aired(2, 4), title='x' * 257),
                dict(aired(2, 5), title='[COLOR red] $INFO')]
        read = Mock(return_value=self.snapshot(rows))
        self.assertTrue(self.flow.choose(None, read=read, show_titles=True))
        self.flow.picker.assert_called_once_with(('S2E1 · Unwatched', 'S2E2 · Watched', 'S2E3 · Unwatched',
                                                  'S2E4 · Unwatched', 'S2E5 · Unwatched · (COLOR red) ＄INFO'))
        self.assertEqual(read.call_count, 2)
        self.assertFalse(self.flow.choose(None, read=read, show_titles=True, episode_key=(2, 2), picker=lambda _: -1))
        self.assertNotEqual(self.flow.request(), 'accepted')
        self.flow.local.assert_not_called()

    def test_renamed_confirmation_or_withdrawal_during_source_choice_cannot_record(self):
        rows = [dict(aired(2, 1), title='First')]
        snapshot = self.snapshot(rows)

        def change(_):
            rows[0]['title'] = 'Second'
            return 0

        self.assertFalse(self.flow.choose(None, read=lambda: snapshot, episode_key=(2, 1),
                                          show_titles=True, picker=change))
        self.assertTrue(self.case.index.publish(snapshot))
        self.assertTrue(self.flow.choose(None, show_titles=True))
        self.flow.picker.assert_called_once_with(('S2E1 · Unwatched · Second',))

        def withdraw(*_):
            self.case.index.withdraw()
            return 0

        self.assertNotEqual(self.flow.request(withdraw), 'accepted')
        self.assertFalse(self.case.source.recorded)

    def test_latest_name_after_range_is_bound_through_source_confirmation(self):
        rows = [dict(aired(2, i), title='First') for i in range(1, 12)]
        snapshot = self.snapshot(rows)
        self.assertTrue(self.case.index.publish(snapshot))

        def correct(*_):
            rows[-1]['title'] = 'Corrected'
            self.case.index.publish(snapshot)
            return 1

        self.assertTrue(self.flow.choose(None, range_picker=correct, show_titles=True))
        self.flow.picker.assert_called_once_with(('S2E11 · Unwatched · Corrected',))
        self.assertEqual(self.case.series.call_count, 3)

        def rename(*_):
            rows[-1]['title'] = 'Different'
            self.case.index.publish(snapshot)
            return 0

        self.assertNotEqual(self.flow.request(rename), 'accepted')
        self.assertFalse(self.case.source.recorded)

    def test_invalid_or_unbounded_title_request_never_opens_a_menu(self):
        self.assertFalse(self.flow.choose(None, show_titles=1))
        self.assertFalse(self.flow.choose(None, show_titles=True, compact=False, range_picker=None))
        self.case.series.assert_not_called()
        self.flow.picker.assert_not_called()

"""Compare immutable refreshes with ordinary mutable episode fixtures."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_episode_ranges as ranges
from test_skin_seasons import aired
from test_skin_source import EPISODE, local
from tools import skin_episodes
from tools.skin_episodes import EpisodeIndex, choose_episode
from tools.skin_source import SkinSource


class EpisodeIndexTests(TestCase):
    def setUp(self):
        case = self.case = ranges.EpisodeRangeTests()
        case.setUp()
        self.index = EpisodeIndex('viewer', 4, 8)
        self.assertTrue(self.index.publish(case.view))

    def choose(self, reader=None, prompt=None):
        return choose_episode(self.case.rows, self.case.show, self.index if reader is None else reader,
                              self.case.episode, range_picker=prompt or self.case.ranges)

    def test_last_of_five_thousand_reaches_recorder_with_one_full_series_validation(self):
        view = replace(self.case.view, series=[aired(2, i) for i in range(5000, 0, -1)])
        self.case.ranges.side_effect = [1, 9, 9]
        self.case.episode.return_value = 24
        source = SkinSource(self.case.rows, lambda: False)
        validator = skin_episodes.trakt_views._regular_progress
        with patch.object(skin_episodes.trakt_views, '_regular_progress', wraps=validator) as scans:
            self.assertTrue(self.index.publish(view))
            choice = self.choose()
            expected = dict(EPISODE, episode=5000)
            self.assertEqual(choice.identity(self.case.rows, self.case.show), expected)
            status = source.choose(self.case.show, choice, requested=True,
                                   local=[local(expected)], picker=lambda *_: 0)
            self.assertEqual(status, 'accepted')
            scans.assert_called_once()
        self.assertEqual(len(source.recorded), 1)

    def test_update_is_explicit_and_cannot_retarget_the_last_option(self):
        self.case.view.series.clear()
        choice = self.choose()
        self.assertIsNotNone(choice)
        self.assertFalse(self.index.publish(self.case.view))
        self.assertIsNone(choice.identity(self.case.rows, self.case.show))

    def test_changed_episode_while_selecting_range_retires_even_a_retained_revision(self):
        revision = self.index()
        changed = [dict(item, trakt_id=item['trakt_id'] + 100) for item in self.case.view.series]

        def refresh(_):
            self.index.publish(replace(self.case.view, series=changed))
            return 1

        self.assertIsNone(self.choose(lambda: revision, refresh))
        self.case.episode.assert_not_called()
        self.assertIsNotNone(self.choose())

    def test_bad_scope_rollback_and_duplicate_each_withdraw_the_old_page(self):
        view = self.case.view
        for invalid in (replace(view, account='other'), replace(view, generation=5),
                        replace(view, as_of=view.as_of - timedelta(seconds=1)),
                        replace(view, series=[*view.series, view.series[-1]]),
                        replace(view, series=[aired(2, 1), dict(aired(2, 2), show_id=9)])):
            self.assertTrue(self.index.publish(view))
            self.assertFalse(self.index.publish(invalid))
            self.assertIsNone(self.choose())
        self.case.episode.assert_not_called()

    def test_withdrawal_during_source_prompt_blocks_recording(self):
        choice = self.choose()
        title = choice.identity(self.case.rows, self.case.show)
        source = SkinSource(self.case.rows, lambda: False)
        prompt = Mock(side_effect=lambda *_: self.index.withdraw() or 0)
        status = source.choose(self.case.show, choice, requested=True, local=[local(title)], picker=prompt)
        prompt.assert_called_once()
        self.assertNotEqual(status, 'accepted')
        self.assertEqual(source.recorded, ())

    def test_final_probe_can_replace_even_an_identical_revision(self):
        choice = self.choose()
        self.assertIsNone(choice.identity(self.case.rows, self.case.show,
                                          final_check=lambda: self.index.publish(self.case.view)))
        self.assertIsNone(choice.identity(self.case.rows, self.case.show))

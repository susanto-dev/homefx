"""Explicit fixture selection through single-use resolution and dispatch."""
import unittest
from unittest.mock import ANY, Mock

from tools.direct_playback import PlaybackResult, play_selected
from tools.direct_selection import DirectSelection
from resources.lib.debrid_client import Download


MOVIE = {'kind': 'movie', 'trakt_id': 19}
LINK = 'https://host.example/fixture'
MEDIA = 'https://cdn.example/clip_1.mp4'


class DirectDispatchTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock()
        self.session.current_generation.return_value = 7
        self.session.unrestrict.return_value = Download('demo', MEDIA, 'other.mkv', 42)
        self.player = Mock(return_value=True)

    def selected(self):
        return DirectSelection(MOVIE, LINK, 7).confirm(
            title_matches=True, authorized=True, host_supported=True)

    def play(self, selection, title=MOVIE, cancelled=lambda: False):
        return play_selected(selection, title, 7, self.session, self.player, cancelled)

    def test_dispatch_keeps_the_confirmed_title_during_navigation(self):
        title = MOVIE.copy()

        def navigate():
            title['trakt_id'] += 1
            return False

        self.assertEqual(self.play(self.selected(), title, navigate), PlaybackResult.ACCEPTED)
        self.session.unrestrict.assert_called_once_with(LINK, expected_generation=7, cancelled=ANY)
        self.player.assert_called_once_with(MEDIA, MOVIE, 0)

    def test_untrusted_picker_and_stale_title_cannot_reach_session(self):
        self.assertEqual(self.play(Mock()), PlaybackResult.INVALID_INPUT)
        selection = self.selected()
        self.assertEqual(self.play(selection, dict(MOVIE, trakt_id=20)), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(self.play(selection), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(self.session.mock_calls, [])
        self.player.assert_not_called()

    def test_cancellation_spends_the_decision_even_before_resolution(self):
        selection = self.selected()
        self.assertEqual(self.play(selection, cancelled=lambda: True), PlaybackResult.CANCELLED)
        self.assertEqual(self.play(selection), PlaybackResult.SOURCE_MISSING)
        self.session.unrestrict.assert_not_called()
        self.player.assert_not_called()

    def test_clock_cancellation_after_resolution_blocks_standalone_player(self):
        cancelled = False

        def clock():
            nonlocal cancelled
            if self.session.unrestrict.called:
                cancelled = True
            return 0

        selection = self.selected()
        result = play_selected(selection, MOVIE, 7, self.session, self.player, lambda: cancelled, clock=clock)
        self.assertEqual(result, PlaybackResult.CANCELLED)
        self.assertEqual(self.play(selection), PlaybackResult.SOURCE_MISSING)
        self.session.unrestrict.assert_called_once_with(LINK, expected_generation=7, cancelled=ANY)
        self.player.assert_not_called()

    def test_clock_account_change_after_resolution_blocks_standalone_player(self):
        def clock():
            if self.session.unrestrict.called:
                self.session.current_generation.return_value = 8
            return 0

        result = play_selected(self.selected(), MOVIE, 7, self.session, self.player, lambda: False, clock=clock)
        self.assertEqual(result, PlaybackResult.SESSION_CHANGED)
        self.session.unrestrict.assert_called_once_with(LINK, expected_generation=7, cancelled=ANY)
        self.player.assert_not_called()

    def test_slow_standalone_account_check_cannot_outlive_resolution_deadline(self):
        now = 0

        def slow_check():
            nonlocal now
            now = 60
            return 7

        def clock():
            if self.session.unrestrict.called:
                self.session.current_generation.side_effect = slow_check
            return now

        selection = self.selected()
        self.assertEqual(play_selected(selection, MOVIE, 7, self.session, self.player,
                                       lambda: False, clock=clock), PlaybackResult.EXPIRED)
        self.assertEqual(self.play(selection), PlaybackResult.SOURCE_MISSING)
        self.session.unrestrict.assert_called_once_with(LINK, expected_generation=7, cancelled=ANY)
        self.player.assert_not_called()

    def test_final_standalone_clock_probe_cannot_mask_shutdown_or_rollback(self):
        for expected in (PlaybackResult.STATE_UNAVAILABLE, PlaybackResult.CANCELLED):
            with self.subTest(expected=expected):
                readings = iter((0, 1, 2))
                cancelled = Mock(return_value=False)

                def clock():
                    tick = next(readings, None)
                    if tick is not None:
                        return tick
                    if expected == PlaybackResult.CANCELLED:
                        cancelled.return_value = True
                        return 3
                    return 1

                result = play_selected(self.selected(), MOVIE, 7, self.session, self.player,
                                       cancelled, clock=clock)
                self.assertEqual(result, expected)
        self.assertEqual(self.session.unrestrict.call_count, 2)
        self.player.assert_not_called()

    def test_noncallable_recorder_blocks_resolution(self):
        result = play_selected(self.selected(), MOVIE, 7, self.session, None, lambda: False)
        self.assertEqual(result, PlaybackResult.STATE_UNAVAILABLE)
        self.session.unrestrict.assert_not_called()

    def test_post_resolution_account_change_blocks_dispatch(self):
        self.session.current_generation.side_effect = [7, 8]
        self.assertEqual(self.play(self.selected()), PlaybackResult.SESSION_CHANGED)
        self.session.unrestrict.assert_called_once_with(LINK, expected_generation=7, cancelled=ANY)
        self.player.assert_not_called()

    def test_only_a_synthetic_media_fixture_can_reach_the_recorder(self):
        for url in ('https://other.example/clip', 'https://cdn.example:443/clip',
                    MEDIA + '?key=test', MEDIA + '#part', MEDIA + '|Cookie=test',
                    MEDIA + '/../other', MEDIA + '%20', MEDIA + '.exe', MEDIA + '\n', None):
            with self.subTest(url=url):
                self.session.unrestrict.return_value = Download('demo', url, 'clip.mp4', 42)
                self.assertEqual(self.play(self.selected()), PlaybackResult.RESOLVE_FAILED)
        self.player.assert_not_called()

    def test_lost_acknowledgement_does_not_reissue_resolution_or_dispatch(self):
        selection = self.selected()
        self.player.side_effect = TimeoutError('fixture')
        self.assertEqual(self.play(selection), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(self.play(selection), PlaybackResult.SOURCE_MISSING)
        self.session.unrestrict.assert_called_once_with(LINK, expected_generation=7, cancelled=ANY)
        self.player.assert_called_once_with(MEDIA, MOVIE, 0)

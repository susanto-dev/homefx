"""A provider recording exposes embedded track choices only on explicit request."""
import unittest
from unittest.mock import Mock

from tools.direct_tracks import EmbeddedTracks


class EmbeddedTracksTests(unittest.TestCase):
    def setUp(self):
        self.player = Mock(spec=['getAvailableSubtitleStreams', 'setSubtitleStream'])
        self.player.getAvailableSubtitleStreams.return_value = ['eng', 'https://cdn.example/private']
        self.active = Mock(return_value=True)
        self.tracks = EmbeddedTracks(self.player, self.active)

    def test_no_implicit_selection_or_search_when_unavailable(self):
        picker = Mock()
        for request in (None, False, 1, 'yes'):
            self.assertEqual(self.tracks.select_subtitle(picker, requested=request), 'ignored')
        self.active.assert_not_called()
        self.player.getAvailableSubtitleStreams.assert_not_called()
        self.player.getAvailableSubtitleStreams.return_value = []
        self.assertEqual(self.tracks.select_subtitle(picker, requested=True), 'unavailable')
        picker.assert_not_called()
        self.player.setSubtitleStream.assert_not_called()
        self.assertFalse(self.tracks.busy)

    def test_unavailable_control_releases_reservation_for_a_fresh_request(self):
        picker = Mock(return_value=1)
        self.player.setSubtitleStream = None
        self.assertEqual(self.tracks.select_subtitle(picker, requested=True), 'unavailable')
        self.assertFalse(self.tracks.busy)
        picker.assert_not_called()

        self.player.setSubtitleStream = Mock(return_value=None)
        self.assertEqual(self.tracks.select_subtitle(picker, requested=True), 'selected')
        picker.assert_called_once()
        self.player.setSubtitleStream.assert_called_once_with(1)

    def test_picker_and_uncertain_setter_exclude_nested_requests_without_leaking_path(self):
        nested, states = Mock(), []

        def overlap():
            states.append((self.tracks.busy, self.tracks.select_subtitle(nested, requested=True)))

        def pick(labels):
            overlap()
            return 0

        def lost_acknowledgement(index):
            overlap()
            raise TimeoutError('private')

        picker = Mock(side_effect=pick)
        self.player.setSubtitleStream.side_effect = lost_acknowledgement
        self.assertEqual(self.tracks.select_subtitle(picker, requested=True, preferred='eng'), 'uncertain')
        picker.assert_called_once_with(('1. eng (preferred)', '2. Unknown'))
        self.player.setSubtitleStream.assert_called_once_with(0)
        self.assertEqual(states, [(True, 'busy'), (True, 'busy')])
        nested.assert_not_called()
        self.assertFalse(self.tracks.busy)

    def test_owner_loss_during_post_selection_read_keeps_reservation_until_return(self):
        nested = []
        self.player.setSubtitleStream.return_value = None

        def streams():
            if self.player.setSubtitleStream.called:
                nested.append(self.tracks.select_subtitle(Mock(), requested=True))
                self.active.return_value = False
            return ['eng']

        self.player.getAvailableSubtitleStreams.side_effect = streams
        self.assertEqual(self.tracks.select_subtitle(lambda _: 0, requested=True), 'uncertain')
        self.assertEqual(nested, ['busy'])
        self.player.setSubtitleStream.assert_called_once_with(0)
        self.assertFalse(self.tracks.busy)

    def test_guard_owns_reservation_until_stale_result(self):
        states = []

        def guard():
            states.append(self.tracks.busy)
            return False

        self.active.side_effect = guard
        self.assertEqual(self.tracks.select_subtitle(Mock(), requested=True), 'stale')
        self.assertEqual(states, [True])
        self.player.getAvailableSubtitleStreams.assert_not_called()
        self.assertFalse(self.tracks.busy)

    def test_replaced_control_requires_a_new_choice_even_for_identical_streams(self):
        original = self.player.setSubtitleStream
        replacement = Mock(return_value=None)

        def swap(_):
            self.player.setSubtitleStream = replacement
            return 0

        self.assertEqual(self.tracks.select_subtitle(swap, requested=True), 'stale')
        original.assert_not_called()
        replacement.assert_not_called()
        self.assertFalse(self.tracks.busy)
        self.assertEqual(self.tracks.select_subtitle(lambda _: 1, requested=True), 'selected')
        replacement.assert_called_once_with(1)

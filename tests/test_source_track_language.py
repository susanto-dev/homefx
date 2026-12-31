"""Compact language selection across the independent recording menu."""
from unittest import TestCase
from unittest.mock import Mock

import test_source_handoff as handoff
from tools.source_handoff import SourceHandoff


class SourceTrackLanguageTests(TestCase):
    def setUp(self):
        self.flow = handoff.SourceHandoffTests()
        self.flow.setUp()
        self.streams = ['ID'] + ['en'] * 62 + ['id']

    def select(self, events, picker, language='id'):
        return self.flow.menu.select_subtitle(events, picker, requested=True, compact=True, language=language)

    def test_confirmed_host_choice_remains_manual_without_another_resolution(self):
        flow = self.flow
        _, ticket = flow.choose()
        self.assertEqual(flow.menu.play_host(ticket, handoff.TITLE), 'accepted')
        events = flow.menu.host_callbacks
        events.callback('onAVStarted')()
        flow.player.getAvailableSubtitleStreams.return_value = self.streams
        flow.player.setSubtitleStream.return_value = None
        self.assertEqual(self.select(events, self.fail, 'fr'), 'no_match')
        self.assertEqual(self.select(events, lambda *_: -1), 'cancelled')
        flow.player.setSubtitleStream.assert_not_called()
        picker = Mock(return_value=1)
        self.assertEqual(self.select(events, picker), 'selected')
        picker.assert_called_once_with(('1. id', '64. id'), 0)
        flow.player.setSubtitleStream.assert_called_once_with(63)
        flow.provider.unrestrict.assert_called_once()
        self.assertEqual(flow.menu.search_local_subtitles(events, self.fail, requested=True), 'stale')

    def test_supplied_media_switch_during_range_cannot_show_second_menu(self):
        player = Mock()
        player.play.return_value = None
        url = 'https://media.example/demo.mp4'
        player.getPlayingFile.return_value = url
        player.getAvailableSubtitleStreams.return_value = self.streams
        flow = self.flow
        flow.menu = SourceHandoff(7, lambda: False, lambda: 7, media_player=player)
        self.assertEqual(flow.choose(0, local=[], supplied=[handoff.row(url)]), ('accepted', None))
        events = flow.menu.media_callbacks
        events.callback('onAVStarted')()

        def switch(labels, focus):
            player.getPlayingFile.return_value = 'https://media.example/other.mp4'
            return 0

        prompt = Mock(side_effect=switch)
        self.assertEqual(self.select(events, prompt, 'en'), 'stale')
        prompt.assert_called_once()
        player.setSubtitleStream.assert_not_called()

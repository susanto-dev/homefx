"""One explicit selection across synthetic provider sessions and a recording player."""
import unittest
from unittest.mock import Mock
from urllib.parse import parse_qs

from test_account_assembly_workflows import response
from test_debrid_readiness import DebridFixture
from resources.lib.playback import PlaybackResult
from tools.direct_playback import play_selected
from tools.direct_selection import DirectSelection


EPISODE = {'kind': 'episode', 'show_trakt_id': 23, 'season': 1, 'episode': 2}
SOURCE = 'https://host.example/chosen'
MEDIA = 'https://cdn.example/resolved'
RESOLVED = response(dict(id='fixture', filename='unrelated.mkv', filesize=10, download=MEDIA))


class DirectJourneyTests(DebridFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.player = Mock(return_value=True)

    def confirmed(self, generation, link=SOURCE):
        return DirectSelection(EPISODE, link, generation).confirm(
            title_matches=True, authorized=True, host_supported=True)

    def dispatch(self, selection, generation):
        return play_selected(selection, EPISODE, generation, self.open().session,
                             self.player, lambda: False, clock=lambda: self.fixture.tick[0])

    def assert_resolution(self, account):
        headers, form = b''.join(self.network.sockets[-1].sent).split(b'\r\n\r\n', 1)
        self.assertTrue(headers.startswith(b'POST /rest/1.0/unrestrict/link HTTP/1.1'))
        self.assertIn(f'Authorization: Bearer synthetic-access-{account}'.encode(), headers)
        self.assertEqual(parse_qs(form.decode(), keep_blank_values=True, strict_parsing=True), {'link': [SOURCE]})

    def test_replacement_requires_its_own_selection_before_one_dispatch(self):
        first = self.initial.generation
        original = self.confirmed(first, 'https://host.example/original')
        rebound = self.confirmed(first, 'https://host.example/original')
        self.login('second')
        second = self.snapshot().generation
        before = len(self.network.calls)
        self.assertEqual(self.dispatch(original, first), PlaybackResult.SESSION_CHANGED)
        self.assertEqual(self.dispatch(rebound, second), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(self.network.calls), before)
        self.player.assert_not_called()

        chosen = self.confirmed(second)
        self.network.responses.append(RESOLVED)
        self.assertEqual(self.dispatch(chosen, second), PlaybackResult.ACCEPTED)
        self.assertEqual(self.dispatch(chosen, second), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(self.network.calls), before + 1)
        self.assert_resolution('second')
        self.player.assert_called_once_with(MEDIA, EPISODE, 0)

    def test_truncated_reply_spends_selection_even_across_fresh_sessions(self):
        generation = self.initial.generation
        chosen = self.confirmed(generation)
        before = len(self.network.calls)
        self.network.responses.append(RESOLVED[:-5])
        self.assertEqual(self.dispatch(chosen, generation), PlaybackResult.RESOLVE_FAILED)
        self.assertEqual(self.dispatch(chosen, generation), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(self.network.calls), before + 1)
        self.assert_resolution('first')
        self.player.assert_not_called()

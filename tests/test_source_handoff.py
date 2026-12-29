"""One personal source menu across two recording-only paths."""
import unittest
from unittest.mock import Mock

from tools.source_handoff import SourceHandoff
from resources.lib.debrid_client import Account, Download

TITLE = {'kind': 'episode', 'show_trakt_id': 12, 'season': 2, 'episode': 3}
LOCAL = '/homefx-rehearsal/menu.mkv'
HOST = 'https://host.example/demo'
MEDIA = 'https://cdn.example/demo.mp4'
YES = dict(authorized=True, title_matches=True, host_supported=True)


def row(fixture):
    return dict(identity=TITLE.copy(), fixture=fixture, authorized=True, generation=7)


class SourceHandoffTests(unittest.TestCase):
    def setUp(self):
        self.current, self.cancelled = 7, False
        self.provider = Mock()
        self.provider.status.return_value = dict(state='ready', generation=7, login='idle')
        self.provider.current_generation.return_value = 7
        self.provider.account.return_value = Account('free', 0, '2030-01-01T00:00:00Z')
        self.provider.unrestrict.return_value = Download('fixture', MEDIA, 'demo.mp4', 42)
        self.local = Mock()
        self.local.play.return_value = None
        self.player = Mock(return_value=True)
        self.confirm = Mock(return_value=YES)
        self.menu = SourceHandoff(7, lambda: self.cancelled, lambda: self.current,
                                  local_player=self.local, provider=self.provider, host_player=self.player)

    def choose(self, index=1, **changes):
        options = dict(local=[row(LOCAL)], supplied=[row(HOST)], cloud=[],
                       picker=lambda *_: index, confirm=self.confirm)
        return self.menu.choose(TITLE.copy(), **dict(options, **changes))

    def test_local_does_not_consult_provider_and_blocks_new_choice_until_callback_delivery(self):
        self.assertEqual(self.choose(0), ('accepted', None))
        self.local.play.assert_called_once_with(item=LOCAL)
        stopped = self.menu.local_callbacks.callback('onPlayBackStopped')
        self.assertEqual(self.choose(), ('busy', None))
        self.assertEqual(self.provider.mock_calls, [])
        stopped()
        self.assertEqual(self.choose()[0], 'ready')

    def test_host_needs_explicit_confirmation_then_separate_one_use_play_action(self):
        status, ticket = self.choose()
        self.assertEqual(status, 'ready')
        self.confirm.assert_called_once_with(TITLE)
        self.provider.unrestrict.assert_not_called()
        self.player.assert_not_called()
        self.assertEqual(self.menu.play_host(ticket, TITLE), 'accepted')
        self.assertEqual(self.menu.play_host(ticket, TITLE), 'unavailable')
        self.provider.unrestrict.assert_called_once()
        self.player.assert_called_once_with(MEDIA, TITLE, 0)
        self.assertEqual(self.choose(0), ('busy', None))
        self.local.play.assert_not_called()
        self.menu.host_callbacks.callback('onAVStarted')()
        self.menu.host_callbacks.callback('onPlayBackEnded')()
        self.assertEqual(self.choose(0), ('accepted', None))

    def test_back_and_a_new_menu_discard_confirmation_even_for_the_same_title(self):
        _, first = self.choose()
        self.assertEqual(self.choose(-1), ('cancelled', None))
        self.assertEqual(self.menu.play_host(first, TITLE), 'unavailable')
        _, second = self.choose()
        _, latest = self.choose()
        self.assertEqual(self.menu.play_host(second, TITLE), 'unavailable')
        self.provider.unrestrict.assert_not_called()
        self.assertEqual(self.menu.play_host(latest, TITLE), 'accepted')

    def test_conflicting_episode_spends_ticket_without_resolution(self):
        _, ticket = self.choose()
        self.assertEqual(self.menu.play_host(ticket, dict(TITLE, episode=4)), 'source_missing')
        self.assertEqual(self.menu.play_host(ticket, TITLE), 'unavailable')
        self.provider.unrestrict.assert_not_called()

    def test_provider_generation_mismatch_cannot_prepare_under_another_account(self):
        self.provider.current_generation.return_value = 8
        self.provider.status.return_value['generation'] = 8
        self.assertEqual(self.choose(), ('cancelled', None))
        self.provider.account.assert_not_called()
        self.confirm.assert_not_called()

    def test_account_replacement_during_confirmation_discards_answer_and_blocks_nested_choice(self):
        nested = []

        def replace(_):
            nested.append(self.choose(0))
            self.current = 8
            return YES

        self.assertEqual(self.choose(confirm=replace), ('cancelled', None))
        self.assertEqual(nested, [('busy', None)])
        self.local.play.assert_not_called()
        self.provider.unrestrict.assert_not_called()

    def test_cancellation_after_approval_cannot_resume_later(self):
        _, ticket = self.choose()
        self.cancelled = True
        self.assertEqual(self.menu.play_host(ticket, TITLE), 'cancelled')
        self.cancelled = False
        self.assertEqual(self.menu.play_host(ticket, TITLE), 'unavailable')
        self.provider.unrestrict.assert_not_called()

    def test_refused_source_never_falls_back(self):
        self.confirm.return_value = dict(YES, authorized=False)
        self.assertEqual(self.choose(), ('declined', None))
        self.local.play.assert_not_called()
        self.provider.unrestrict.assert_not_called()

    def test_unavailable_routes_do_not_dispatch_or_resolve(self):
        self.assertEqual(self.choose(confirm=None), ('unavailable', None))
        self.assertEqual(self.choose(supplied=[row('https://media.example/file.mp4')]), ('unavailable', None))
        self.assertEqual(self.choose(2, cloud=[row('cloud:one')]), ('unavailable', None))
        self.assertEqual(self.choose(0, local=[], supplied=[], enabled=True, reviewed=True,
                                     configured=True, search=lambda _: [row(HOST)]), ('unavailable', None))
        self.assertEqual(self.provider.mock_calls, [])
        self.local.play.assert_not_called()
        self.player.assert_not_called()

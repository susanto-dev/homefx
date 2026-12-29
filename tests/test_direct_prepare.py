"""Account preparation and viewer confirmation precede any synthetic resolution."""
import copy
import pickle
import unittest
from unittest.mock import ANY, Mock

from test_direct_playback import MOVIE, LINK, MEDIA
from tools.direct_playback import play_selected
from tools.direct_session import DirectRecordingSession
from resources.lib.debrid_client import Account, Download
from resources.lib.playback import PlaybackResult

YES = dict(title_matches=True, authorized=True, host_supported=True)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.provider.status.return_value = dict(state='ready', generation=7, login='idle')
        self.provider.current_generation.return_value = 7
        self.provider.account.return_value = Account('free', 0, '2030-01-01T00:00:00Z')
        self.provider.unrestrict.return_value = Download('fixture', MEDIA, 'demo.mp4', 42)
        self.cancelled = False
        self.player = Mock(return_value=True)
        self.recording = DirectRecordingSession(self.provider, self.player, lambda: self.cancelled)

    def prepare(self, confirm):
        return self.recording.prepare(MOVIE, LINK, confirm)

    def test_invalid_title_or_link_does_not_read_the_account(self):
        confirm = Mock()
        for title, link in ((dict(MOVIE, trakt_id=True), LINK), (MOVIE, LINK + '?private')):
            self.assertEqual(self.recording.prepare(title, link, confirm), ('invalid', None, None))
        self.assertEqual(self.provider.mock_calls, [])
        confirm.assert_not_called()

    def test_dialog_sees_only_a_detached_title_and_never_resolves(self):
        observed = []
        original = dict(MOVIE)

        def decide(title):
            observed.append(title.copy())
            title.clear()
            original.clear()
            return YES

        state, selection, generation = self.recording.prepare(original, LINK, decide)
        self.assertEqual((state, generation, observed), ('ready', 7, [MOVIE]))
        self.provider.account.assert_called_once_with(expected_generation=7)
        self.provider.unrestrict.assert_not_called()
        self.player.assert_not_called()
        self.assertEqual(self.recording.play(selection, MOVIE, generation), PlaybackResult.ACCEPTED)
        self.provider.unrestrict.assert_called_once_with(LINK, expected_generation=7, cancelled=ANY)
        self.player.assert_called_once_with(MEDIA, MOVIE, 0)

    def assert_spent(self, selection, generation):
        self.assertEqual(self.recording.play(selection, MOVIE, generation), PlaybackResult.SOURCE_MISSING)
        self.provider.unrestrict.assert_not_called()
        self.player.assert_not_called()

    def test_raw_consumption_discards_prepared_choice_without_returning_link(self):
        _, selection, generation = self.prepare(lambda _: YES)
        self.assertIsNone(selection.consume(MOVIE, generation))
        self.assert_spent(selection, generation)

    def test_standalone_dispatch_cannot_use_a_prepared_choice(self):
        _, selection, generation = self.prepare(lambda _: YES)
        result = play_selected(selection, MOVIE, generation, self.provider, self.player, lambda: False)
        self.assertEqual(result, PlaybackResult.SOURCE_MISSING)
        self.assert_spent(selection, generation)

    def test_copy_cannot_separate_selection_ownership_from_recorder_reservation(self):
        _, selection, generation = self.prepare(lambda _: YES)
        for duplicate in (copy.copy, copy.deepcopy, pickle.dumps):
            with self.subTest(operation=duplicate.__name__):
                with self.assertRaisesRegex(TypeError, '^noncopyable_recording_session$'):
                    duplicate(self.recording)
        self.assertEqual(self.recording.play(selection, MOVIE, generation), PlaybackResult.ACCEPTED)
        self.assertEqual(self.prepare(lambda _: YES), ('busy', None, None))
        self.provider.unrestrict.assert_called_once_with(LINK, expected_generation=generation, cancelled=ANY)
        self.player.assert_called_once_with(MEDIA, MOVIE, 0)

    def test_sharing_provider_and_player_does_not_share_approval(self):
        other = DirectRecordingSession(self.provider, self.player, lambda: False)
        _, selection, generation = self.prepare(lambda _: YES)
        self.assertEqual(other.play(selection, MOVIE, generation), PlaybackResult.SOURCE_MISSING)
        self.assert_spent(selection, generation)

    def test_incomplete_or_failed_confirmation_discards_the_decision(self):
        for answer in (True, {}, dict(YES, title_matches=1), dict(YES, authorized=False), dict(YES, extra=True)):
            self.assertEqual(self.prepare(Mock(return_value=answer)), ('declined', None, None))
        failure = Mock(side_effect=RuntimeError(LINK))
        self.assertEqual(self.prepare(failure), ('unavailable', None, None))
        self.provider.unrestrict.assert_not_called()
        self.player.assert_not_called()

    def test_changed_local_state_after_approval_needs_new_confirmation(self):
        for expected in ('cancelled', 'changed', 'unavailable'):
            self.cancelled = False
            status = self.provider.status.return_value
            status.update(state='ready', login='idle')

            def respond(_, reason=expected, current=status):
                if reason == 'cancelled':
                    self.cancelled = True
                elif reason == 'changed':
                    current['state'] = 'refresh_required'
                else:
                    current['login'] = 'pending'
                return YES

            self.assertEqual(self.prepare(respond), (expected, None, None))
        self.assertEqual(self.provider.account.call_count, 3)
        self.provider.unrestrict.assert_not_called()

    def test_cancel_during_owner_check_blocks_prompt_or_discards_approval(self):
        for after_approval in (False, True):
            with self.subTest(after_approval=after_approval):
                self.cancelled = False
                self.provider.account.reset_mock()
                confirm = Mock(return_value=YES)

                def owner(approved=after_approval, prompt=confirm):
                    if self.provider.account.called and prompt.called == approved:
                        self.cancelled = True
                    return 7

                self.provider.current_generation.side_effect = owner
                self.assertEqual(self.prepare(confirm), ('cancelled', None, None))
                self.assertEqual(confirm.call_count, int(after_approval))
                self.provider.account.assert_called_once_with(expected_generation=7)
                self.provider.unrestrict.assert_not_called()
                self.player.assert_not_called()

    def test_account_switch_during_post_approval_shutdown_probe_discards_choice(self):
        approved = False
        checked = False

        def confirm(_):
            nonlocal approved
            approved = True
            return YES

        def owner():
            nonlocal checked
            checked = approved
            return self.provider.status.return_value['generation']

        def cancelled():
            if checked:
                self.provider.status.return_value['generation'] = 8
            return False

        self.provider.current_generation.side_effect = owner
        recording = DirectRecordingSession(self.provider, self.player, cancelled)
        self.assertEqual(recording.prepare(MOVIE, LINK, confirm), ('changed', None, None))
        self.provider.account.assert_called_once_with(expected_generation=7)
        self.provider.unrestrict.assert_not_called()
        self.player.assert_not_called()

    def test_nested_prepare_and_play_are_blocked_without_consuming_existing_selection(self):
        _, first, generation = self.prepare(lambda _: YES)
        blocked = []
        nested = Mock()

        def overlap(_):
            blocked.append(self.prepare(nested))
            blocked.append(self.recording.play(first, MOVIE, generation))
            return None

        self.assertEqual(self.prepare(overlap), ('declined', None, None))
        self.assertEqual(blocked, [('busy', None, None), PlaybackResult.ALREADY_ATTEMPTED])
        self.assertEqual(self.recording.play(first, MOVIE, generation), PlaybackResult.ACCEPTED)
        self.assertEqual(self.prepare(nested), ('busy', None, None))
        nested.assert_not_called()
        self.assertEqual(self.provider.account.call_count, 2)
        self.provider.unrestrict.assert_called_once()
        self.player.assert_called_once()

    def test_refresh_after_known_stop_allows_a_fresh_explicit_check(self):
        _, first, generation = self.prepare(lambda _: YES)
        self.assertEqual(self.recording.play(first, MOVIE, generation), PlaybackResult.ACCEPTED)
        self.recording.callbacks.callback('onPlayBackStopped')()
        self.provider.status.return_value['state'] = 'refresh_required'

        def refresh(*, expected_generation):
            self.provider.status.return_value.update(state='ready', generation=8)
            self.provider.current_generation.return_value = 8
            return self.provider.account.return_value

        self.provider.account.side_effect = refresh
        prompt = Mock(return_value=YES)
        self.assertEqual(self.prepare(prompt), ('changed', None, None))
        prompt.assert_not_called()
        self.assertIsNone(self.recording.callbacks)
        self.provider.account.side_effect = None
        state, selection, generation = self.prepare(prompt)
        self.assertEqual((state, generation), ('ready', 8))
        prompt.assert_called_once_with(MOVIE)
        self.provider.unrestrict.assert_called_once()
        self.assertEqual(self.recording.play(selection, MOVIE, generation), PlaybackResult.ACCEPTED)
        self.assertEqual(self.provider.unrestrict.call_count, 2)
        self.provider.unrestrict.assert_called_with(LINK, expected_generation=8, cancelled=ANY)

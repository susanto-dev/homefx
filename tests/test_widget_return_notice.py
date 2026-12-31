"""Failed tagged returns explain the next step without replaying a saved route."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_episode_details as episodes
import test_widget_tagged_local as lists
from resources.lib.trakt_auth import AuthError, TokenSet
from resources.lib.trakt_client import ApiError, Response
from resources.lib.trakt_list_ui import ListResult
from resources.lib.trakt_tokens import TokenStore


class ReturnNoticeTests(TestCase):
    def stopped(self):
        case = lists.TaggedWidgetTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        tags = case.start()
        case.stop(tags)
        return case, tags

    def test_withdrawal_during_folder_construction_explains_spent_return_once(self):
        case, tags = self.stopped()
        view = case.refresh(case.ref)
        current = view['guard']
        guard = Mock(side_effect=lambda: 'changed' if guard.call_count >= 3 else current())
        view['guard'] = guard
        read = Mock(return_value=view)
        self.assertIsNone(case.widget.take_folder(read, requested=True, origins=tags))
        self.assertEqual(guard.call_count, 3)
        self.assertEqual(case.widget.take_return_notice(origins=tags), ListResult('unavailable'))
        self.assertIsNone(case.widget.take_return_notice(origins=tags))
        self.assertIsNone(case.widget.take_folder(read, requested=True, origins=tags))
        read.assert_called_once_with(case.ref)

    def test_abandoned_refresh_explains_wait_then_login_without_replaying_any_read(self):
        for expired in (False, True):
            with self.subTest(expired=expired):
                case, tags = self.stopped()
                widget = case.widget
                self.assertIsNotNone(case.store.claim_refresh(case.store.snapshot().generation))
                self.assertIsNone(widget.take_folder(case.refresh, requested=True, origins=tags))
                if expired:
                    # Another local invocation observes the expired claim.
                    self.assertEqual(TokenStore(case.profile, clock=lambda: 10**11).snapshot().state, 'reauth')
                status = Mock(side_effect=case.reopen()._session.status)
                for wrong in ((), tags * 2, (object(),)):
                    self.assertIsNone(widget.take_return_notice(origins=wrong, local_status=status))
                status.assert_not_called()
                note = widget.take_return_notice(origins=tags, local_status=status)
                self.assertEqual(note, ListResult('authorization_needed' if expired else 'busy'))
                self.assertIn('account setup' if expired else 'Try again later', note.message)
                self.assertIsNone(widget.take_return_notice(origins=tags, local_status=status))
                status.assert_called_once_with()
                self.assertIsNone(widget.take_focus(case.refresh, origins=tags))
                case.refresh.assert_not_called()
                self.assertEqual(case.calls, [])
                case.record.assert_called_once()

    def test_disconnected_or_reconnected_profile_needs_an_explicit_new_view(self):
        for restored in (False, True):
            with self.subTest(restored=restored):
                case, tags = self.stopped()
                case.store.disconnect()
                self.assertIsNone(case.widget.take_focus(case.refresh, origins=tags))
                if restored:
                    case.store.install(TokenSet('synthetic-b', 'synthetic-new', 10000))
                note = case.widget.take_return_notice(origins=tags, local_status=case.reopen()._session.status)
                self.assertEqual(note, ListResult('changed' if restored else 'authorization_needed'))
                self.assertIsNone(case.widget.take_focus(case.refresh, origins=tags))
                case.refresh.assert_not_called()
                self.assertEqual(case.calls, [])

    def test_rate_limit_on_reopened_detail_reports_wait_without_second_request(self):
        case, tags = self.stopped()
        case.intercept = lambda path: Response(429, {'retry-after': '60'})
        reader = case.reopen().widget_details
        self.assertIsNone(case.widget.take_list_details(reader, requested=True, origins=tags))
        status = Mock()
        self.assertEqual(case.widget.take_return_notice(origins=tags, local_status=status), ListResult('limited'))
        status.assert_not_called()
        self.assertIsNone(case.widget.take_focus(case.refresh, origins=tags))
        self.assertEqual(case.calls, ['/users/settings'])
        case.refresh.assert_not_called()

    def test_episode_failure_keeps_video_guidance_without_reader_text_or_season_fallback(self):
        for error, state in ((ApiError('transport'), 'offline'), (AuthError('refresh_busy'), 'busy'),
                             (AuthError('reauthentication_required'), 'authorization_needed'),
                             (RuntimeError('private'), 'failed'), (ApiError('private'), 'failed'),
                             (AuthError(['private']), 'failed')):
            with self.subTest(state=state):
                episode = episodes.EpisodeDetailReturnTests()
                self.addCleanup(episode.doCleanups)
                episode.setUp()
                episode.start()
                episode.read.side_effect = error
                self.assertIsNone(episode.details())
                note = episode.widget.take_return_notice(origins=episode.tags)
                self.assertEqual(note, ListResult(state))
                self.assertNotIn('private', repr(note) + note.message)
                episode.spent()

    def test_cancel_during_local_status_discards_notice_and_prevents_reentry(self):
        case, tags = self.stopped()
        case.preferences.clear_all()
        self.assertIsNone(case.widget.take_focus(case.refresh, origins=tags))
        nested = []

        def status():
            nested.append(case.widget.take_return_notice(origins=tags))
            case.abort = True
            return {'state': 'ready'}

        self.assertIsNone(case.widget.take_return_notice(origins=tags, local_status=status))
        case.abort = False
        self.assertEqual(nested, [None])
        self.assertIsNone(case.widget.take_return_notice(origins=tags))
        self.assertEqual(case.calls, [])

    def test_unavailable_status_or_withdrawn_title_never_falls_back_to_old_folder(self):
        for withdrawn in (False, True):
            with self.subTest(withdrawn=withdrawn):
                case, tags = self.stopped()
                if withdrawn:
                    case.items.pop(0)
                else:
                    case.store.disconnect()
                self.assertIsNone(case.widget.take_folder(case.refresh, requested=True, origins=tags))
                status = Mock(side_effect=RuntimeError('private local path'))
                note = case.widget.take_return_notice(origins=tags, local_status=status)
                self.assertEqual(note, ListResult('unavailable' if withdrawn else 'failed'))
                self.assertEqual(status.call_count, 0 if withdrawn else 1)
                self.assertIsNone(case.widget.take_focus(case.refresh, origins=tags))
                self.assertEqual(case.refresh.call_count, 1 if withdrawn else 0)

    def test_new_recording_cannot_inherit_or_revive_withdrawn_row_notice(self):
        case, tags = self.stopped()
        item = case.items.pop(0)
        self.assertIsNone(case.widget.take_focus(case.refresh, origins=tags))
        case.items.insert(0, item)
        new = case.start()
        case.stop(new)
        self.assertIsNone(case.widget.take_return_notice(origins=tags))
        self.assertIsNone(case.widget.take_return_notice(origins=new))
        self.assertEqual(case.widget.take_focus(case.refresh, origins=new), 0)
        self.assertIsNone(case.widget.take_return_notice(origins=new))

"""Guidance for the last explicit season read on a returned saved page."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_returned_show as returned
import test_widget_tagged_local as tagged
from resources.lib.trakt_auth import AuthError
from resources.lib.trakt_client import ApiError
from resources.lib.trakt_list_ui import ListResult
from resources.lib.trakt_tokens import TokenStore


class SeasonRecoveryTests(TestCase):
    def setUp(self):
        flow = self.flow = returned.ReturnedShowTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.page = flow.page()
        self.calls = flow.data.calls
        self.calls.clear()

    def open(self, read=None):
        return self.page.open_season(0, 1, read or self.flow.read, requested=True, episode_filter='aired_unwatched')

    def notice(self, **options):
        return self.flow.video.take_return_notice(origins=self.flow.tags, **options)

    def test_offline_notice_then_explicit_reopen_keeps_parent_and_uses_three_reads(self):
        failed = Mock(side_effect=ApiError('transport'))
        self.assertIsNone(self.open(failed))
        failed.assert_called_once_with(*self.flow.route)
        for tags in ((), self.flow.tags * 2, (object(),)):
            self.assertIsNone(self.flow.video.take_return_notice(origins=tags))
        self.assertEqual(self.notice(), ListResult('offline'))
        self.assertIsNone(self.notice())
        self.assertEqual(self.page.display()[1], 1)
        self.assertEqual(self.calls, [])
        fresh = self.open()
        self.assertEqual(fresh.select(0, requested=True).identity, self.flow.episode.identity)
        self.assertEqual(len(self.calls), 3)
        self.flow.read.assert_called_once_with(*self.flow.route)
        self.assertIsNone(self.notice())

    def test_limited_or_private_failure_does_not_probe_account_or_retry(self):
        status = Mock()
        for error, expected in ((ApiError('rate_limit'), 'limited'), (RuntimeError('private'), 'failed')):
            with self.subTest(expected=expected):
                read = Mock(side_effect=error)
                self.assertIsNone(self.open(read))
                note = self.notice(local_status=status)
                self.assertEqual(note, ListResult(expected))
                self.assertNotIn('private', note.message)
                self.assertIsNone(self.notice())
                read.assert_called_once()
        self.assertEqual(self.calls, [])
        status.assert_not_called()

    def test_changed_order_retires_guidance_once_without_selecting_the_replacement(self):
        child = self.open()
        view = child.display()
        self.calls.clear()
        view['items'].reverse()
        self.assertIsNone(child.select(0, requested=True))
        self.assertEqual(self.notice(), ListResult('changed'))
        view['items'].reverse()
        self.assertIsNone(child.select(0, requested=True))
        self.assertIsNone(child.display())
        self.assertIsNone(self.notice())
        self.assertEqual(self.calls, [])

    def test_old_child_cannot_replace_newer_error_and_success_clears_it(self):
        old = self.open()
        view = old.display()
        self.assertIsNone(self.open(Mock(side_effect=ApiError('rate_limit'))))
        view['items'].reverse()
        self.assertIsNone(old.display())
        self.assertEqual(self.notice(), ListResult('limited'))
        self.assertIsNone(self.open(Mock(side_effect=ApiError('transport'))))
        self.assertIsNotNone(self.open())
        self.assertIsNone(self.notice())

    def test_episode_binding_correction_reports_changed_without_opening_media(self):
        view = self.flow.read(*self.flow.route)
        original = view['guard']
        guard = Mock(wraps=original)
        child = self.open(lambda *_: dict(view, guard=guard))

        def during_choice():
            original()
            if guard.call_count == 2:
                view['items'].reverse()

        guard.reset_mock()
        guard.side_effect = during_choice
        self.calls.clear()
        self.assertIsNone(child.select(0, requested=True))
        self.assertEqual(guard.call_count, 2)
        self.assertEqual(self.notice(), ListResult('changed'))
        self.assertEqual(self.calls, [])

    def test_local_status_cannot_consume_a_newer_notice_from_a_nested_season_read(self):
        self.assertIsNone(self.open(Mock(side_effect=AuthError('refresh_busy'))))
        limited = Mock(side_effect=ApiError('rate_limit'))

        def status():
            self.open(limited)
            return dict(state='ready')

        self.assertIsNone(self.notice(local_status=status))
        limited.assert_called_once()
        self.assertEqual(self.notice(), ListResult('limited'))
        self.assertIsNone(self.notice())
        self.assertEqual(self.calls, [])


class SeasonRefreshTests(TestCase):
    def test_refresh_claim_after_return_blocks_season_then_reports_local_wait_or_login(self):
        for expired in (False, True):
            with self.subTest(expired=expired):
                case = tagged.TaggedWidgetTests()
                self.addCleanup(case.doCleanups)
                case.setUp()
                tags = case.start()
                case.stop(tags)
                folder = case.widget.take_folder(case.refresh, requested=True, origins=tags)
                self.assertEqual(folder.display()[0]['items'][1]['kind'], 'show')
                case.calls.clear()
                self.assertIsNotNone(case.store.claim_refresh(case.store.snapshot().generation))
                read = Mock()
                self.assertIsNone(folder.open_season(1, 1, read, requested=True))
                if expired:
                    self.assertEqual(TokenStore(case.profile, clock=lambda: 10**11).snapshot().state, 'reauth')
                status = Mock(side_effect=case.reopen()._session.status)
                note = case.widget.take_return_notice(origins=tags, local_status=status)
                self.assertEqual(note, ListResult('authorization_needed' if expired else 'busy'))
                self.assertIsNone(case.widget.take_return_notice(origins=tags, local_status=status))
                status.assert_called_once_with()
                read.assert_not_called()
                case.refresh.assert_called_once()
                case.record.assert_called_once()
                self.assertEqual(case.calls, [])

"""A successful return can lose access before the next redraw or selection."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_returned_show as returned
import test_widget_tagged_local as tagged
from resources.lib.trakt_client import ApiError
from resources.lib.trakt_list_ui import ListResult


class FolderRecoveryTests(TestCase):
    def setUp(self):
        case = self.case = tagged.TaggedWidgetTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.tags = case.start()
        case.stop(self.tags)
        self.folder = case.widget.take_folder(case.refresh, requested=True, origins=self.tags)
        self.view, self.index = self.folder.display()
        self.status = Mock(side_effect=case.reopen()._session.status)
        case.calls.clear()

    def notice(self):
        return self.case.widget.take_return_notice(origins=self.tags, local_status=self.status)

    def tearDown(self):
        self.case.refresh.assert_called_once_with(self.case.ref)
        self.case.record.assert_called_once()
        self.assertEqual(self.case.calls, [])

    def test_disconnect_after_display_explained_once_across_redraws(self):
        self.case.store.disconnect()
        self.assertIsNone(self.folder.display())
        self.assertIsNone(self.case.widget.take_return_notice(origins=(object(),)))
        self.assertEqual(self.notice(), ListResult('authorization_needed'))
        self.assertIsNone(self.folder.display())
        self.assertIsNone(self.folder.select(self.index, requested=True))
        self.assertIsNone(self.notice())
        self.status.assert_called_once_with()

    def test_refresh_claim_after_display_needs_wait_only_on_explicit_selection(self):
        store = self.case.store
        self.assertIsNotNone(store.claim_refresh(store.snapshot().generation))
        self.assertIsNone(self.folder.select(self.index, requested=False))
        self.assertIsNone(self.notice())
        self.assertIsNone(self.folder.select(self.index, requested=True))
        self.assertEqual(self.notice(), ListResult('busy'))
        self.assertIsNone(self.notice())
        self.status.assert_called_once_with()

    def test_restored_order_clears_stale_guidance_but_not_newer_season_failure(self):
        self.view['items'].reverse()
        self.assertIsNone(self.folder.display())
        self.view['items'].reverse()
        self.assertEqual(self.folder.display()[1], self.index)
        self.assertIsNone(self.notice())
        read = Mock(side_effect=ApiError('rate_limit'))
        self.assertIsNone(self.folder.open_season(1, 1, read, requested=True))
        self.assertIsNotNone(self.folder.display())
        self.assertEqual(self.notice(), ListResult('limited'))
        self.status.assert_not_called()
        read.assert_called_once()


class LostParentTests(TestCase):
    def test_superseded_child_cannot_repeat_notice_or_reappear_on_order_restoration(self):
        flow = returned.ReturnedShowTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        page = flow.page()
        view, focus = page.display()
        child = page.open_season(0, 1, flow.read, requested=True)
        self.assertIsNotNone(child.display())
        flow.data.calls.clear()
        view['items'].reverse()
        self.assertIsNone(page.display())
        self.assertEqual(flow.video.take_return_notice(origins=flow.tags), ListResult('changed'))
        self.assertIsNone(child.display())
        self.assertIsNone(flow.video.take_return_notice(origins=flow.tags))
        view['items'].reverse()
        self.assertEqual(page.display()[1], focus)
        self.assertIsNone(child.select(0, requested=True))
        self.assertEqual(flow.data.calls, [])
        flow.read.assert_called_once()

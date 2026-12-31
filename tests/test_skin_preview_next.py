"""One explicit Next action from a saved list preview without opening progress first."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_saved_next as saved


class PreviewNextTests(TestCase):
    def open(self):
        flow = saved.SavedNextTests()
        self.addCleanup(flow.doCleanups)
        flow.open(search=True)
        del flow.options['list_id']
        self.assertFalse(flow.choose(use_preview=True))
        remote = flow.remote
        remote.edit(403, 'Private')
        self.card = remote.flush()
        self.header = remote.matching_lists()
        remote.press('select')
        self.preview = remote.find_title('Series')
        self.panel = remote.press('select').panel
        self.assertFalse(flow.choose(use_preview=True))
        self.assertTrue(remote.choose_episode(self.panel, flow.case.series, lambda _: 1))
        flow.case.read.assert_not_called()
        return flow

    def test_one_mixed_list_read_to_confirm_then_separate_source_stop_and_return(self):
        flow = self.open()
        catalogue = flow.case.home.rows._snapshot()
        with (patch.object(catalogue, '_containing_pins') as scan,
              patch.object(catalogue, 'preview') as pages):
            self.assertTrue(flow.choose(use_preview=True))
        pages.assert_not_called()
        scan.assert_not_called()
        flow.case.read.assert_called_once_with(flow.case.video.ref)
        flow.case.restart.read.assert_called_once()
        flow.confirm.assert_called_once()
        self.assertEqual(flow.confirm.call_args.args[0].progress, 'Next · S2E1')
        self.assertEqual(flow.remote.panel.episode, 'S2E1')
        self.assertIsNot(flow.remote.panel, self.panel)
        flow.reader.assert_not_called()
        self.assertEqual(flow.video._source.recorded, ())
        handle, args = flow.stop_successor()
        self.assertFalse(flow.video.save_stop(handle, list_id=2, **args))
        self.assertTrue(flow.video.save_stop(handle, **args))
        self.assertEqual(flow.case.read.call_count, 2)
        self.assertEqual(flow.video.take_focus(handle), self.preview)
        self.assertEqual(flow.tabs.press('back'), self.header)
        self.assertEqual(flow.tabs.press('back'), self.card)

    def test_separate_progress_refresh_still_rechecks_before_next(self):
        flow = self.open()
        marked = flow.remote.saved_details(self.panel, flow.case.home, flow.case.restart,
                                           use_preview=True, read_trakt=flow.activity, **flow.options)
        self.assertEqual(marked.panel.progress, 'S1E2 · Completed')
        self.assertTrue(flow.choose(use_preview=True))
        self.assertEqual(flow.remote.panel.episode, 'S2E1')
        self.assertEqual(flow.case.read.call_count, 2)
        self.assertEqual(flow.case.restart.read.call_count, 2)
        self.assertEqual(flow.tabs.press('back'), self.preview)

    def test_decline_does_not_recheck_or_open_a_source(self):
        flow = self.open()
        flow.confirm.return_value = None
        self.assertFalse(flow.choose(use_preview=True))
        flow.full.assert_called_once()
        flow.case.read.assert_called_once()
        flow.confirm.assert_called_once()
        self.assertIsNone(flow.request()[1])
        flow.reader.assert_not_called()
        self.assertEqual(flow.tabs.press('back'), self.preview)
        self.assertEqual(flow.case.restart._path.read_bytes(), flow.original)

    def test_busy_implicit_or_ambiguous_action_never_reads(self):
        flow = self.open()
        with flow.case.home.rows._dialog_lock:
            self.assertFalse(flow.choose(use_preview=True))
        for args in (dict(requested=False), dict(list_id=1), dict(use_preview=1), dict(use_preview=False)):
            args.setdefault('use_preview', True)
            self.assertFalse(flow.choose(**args))
        flow.confirm.assert_not_called()
        flow.activity.assert_not_called()
        flow.case.read.assert_not_called()
        self.assertEqual(flow.tabs.press('back'), self.preview)

    def test_layout_replaced_during_confirmation_withdraws_the_episode(self):
        flow = self.open()

        def replace(_):
            flow.case.home.save()
            return True

        self.assertFalse(flow.choose(use_preview=True, confirm=replace))
        flow.case.read.assert_called_once()
        self.assertIsNone(flow.request()[1])
        flow.reader.assert_not_called()

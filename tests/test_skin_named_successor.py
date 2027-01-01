"""A name on saved Next belongs to the exact series and list preview."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_preview_next as preview
from tools.skin_episodes import EpisodeIndex


class NamedSuccessorTests(TestCase):
    def open(self):
        case = preview.PreviewNextTests()
        self.addCleanup(case.doCleanups)
        flow = case.open()
        flow.full.return_value.series[-1]['title'] = 'Second Light'
        return case, flow

    def test_named_index_and_plain_series_keep_preview_cost_and_focus(self):
        counts = []
        for named in (False, True):
            for indexed in (False, True):
                case, flow = self.open()
                if indexed:
                    index = EpisodeIndex(*flow.case.scope, flow.identity['show_trakt_id'])
                    self.assertTrue(index.publish(flow.full.return_value))
                    flow.full.side_effect = index
                self.assertTrue(flow.choose(use_preview=True, show_titles=named))
                label = 'Second Light' if named else ''
                flow.confirm.assert_called_once()
                panel = flow.confirm.call_args.args[0]
                self.assertEqual((panel.progress, panel.episode_title), ('Next · S2E1', label))
                self.assertEqual((flow.remote.panel.episode, flow.remote.panel.episode_title), ('S2E1', label))
                flow.reader.assert_not_called()
                flow.case.read.assert_called_once()
                flow.case.restart.read.assert_called_once()
                counts.append(flow.full.call_count)
                handle, args = flow.stop_successor()
                self.assertTrue(flow.video.save_stop(handle, **args))
                self.assertEqual(flow.video.take_focus(handle), case.preview)
                self.assertEqual(flow.tabs.press('back'), case.header)
                self.assertEqual(flow.tabs.press('back'), case.card)
        self.assertEqual(counts, [3] * 4)

    def test_changed_name_during_source_prompt_withdraws_recording(self):
        _, flow = self.open()
        self.assertTrue(flow.choose(use_preview=True, show_titles=True))

        def rename(_):
            flow.full.return_value.series[-1]['title'] = 'Correction'
            return 0

        flow.prompt = Mock(side_effect=rename)
        self.assertIsNone(flow.request()[1])
        flow.prompt.assert_called_once()
        self.assertEqual(flow.video._source.recorded, ())
        self.assertEqual(flow.case.restart._path.read_bytes(), flow.original)

    def test_back_after_named_confirmation_does_not_read_a_source(self):
        case, flow = self.open()
        self.assertFalse(flow.choose(use_preview=True, show_titles=1))
        flow.full.assert_not_called()
        flow.confirm.return_value = None
        self.assertFalse(flow.choose(use_preview=True, show_titles=True))
        self.assertEqual(flow.confirm.call_args.args[0].episode_title, 'Second Light')
        flow.full.assert_called_once()
        flow.reader.assert_not_called()
        self.assertEqual(flow.tabs.press('back'), case.preview)

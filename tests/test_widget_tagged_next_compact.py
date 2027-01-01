"""Tagged cross-season Next retains all evidence while narrowing local sources."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_tagged_next as tagged


class TaggedNextCompactTests(TestCase):
    def setUp(self):
        flow = self.flow = tagged.TaggedNextWidgetTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        flow.approve()
        self.files = [tagged.grant(tagged.NEXT, f'/homefx-rehearsal/private-{i}.mkv') for i in range(20)]
        flow.local.return_value = self.files

    def test_flat_reference_reaches_last_of_twenty_with_one_reply(self):
        flow = self.flow
        flow.picker.return_value = 19
        self.assertEqual(flow.choose(), 'accepted')
        self.assertEqual(len(flow.picker.call_args.args[0]), 20)
        self.assertEqual(flow.series.call_count, 3)
        self.assertEqual(flow.record.call_args.args[0], self.files[-1]['fixture'])

    def test_last_file_from_ten_visible_rows_has_own_tag_and_return(self):
        flow = self.flow
        flow.picker.side_effect = [1, 9]
        self.assertEqual(flow.choose(compact=True), 'accepted')
        ranges, files = [call.args[0] for call in flow.picker.call_args_list]
        self.assertEqual(ranges, ('Sources 1–10', 'Sources 11–20'))
        self.assertEqual(files, tuple(f'Source {number} (MKV)' for number in range(11, 21)))
        flow.local.assert_called_once_with(tagged.NEXT)
        self.assertEqual(flow.series.call_count, 4)
        self.assertEqual(flow.record.call_args.args[0], self.files[-1]['fixture'])
        tags = flow.start()
        self.assertNotEqual(tags, flow.tags)
        self.assertEqual(flow.widget.capture('onPlayBackStopped', origins=tags)(), tagged.EventResult.ACCEPTED)
        read = Mock(return_value=tagged.view(tagged.NEXT, 201, flow.current))
        self.assertEqual(flow.widget.take_focus(read, origins=tags), 0)
        read.assert_called_once_with(*tagged.TARGET)

    def test_singleton_still_requires_selection_and_back_spends_approval(self):
        flow = self.flow
        del self.files[11:]
        flow.picker.side_effect = [1, -1]
        self.assertEqual(flow.choose(compact=True), 'cancelled')
        self.assertEqual(flow.picker.call_args.args[0], ('Source 11 (MKV)',))
        self.assertEqual(flow.choose(), 'stale')
        self.assertEqual(flow.series.call_count, 3)
        flow.local.assert_called_once_with(tagged.NEXT)
        flow.record.assert_called_once()

    def test_hidden_grant_withdrawal_at_range_blocks_second_menu(self):
        flow = self.flow

        def change(_):
            self.files[0]['authorized'] = False
            return 1

        flow.picker.side_effect = change
        self.assertEqual(flow.choose(compact=True), 'cancelled')
        flow.picker.assert_called_once()
        self.assertEqual(flow.series.call_count, 2)
        flow.record.assert_called_once()

    def test_series_correction_before_file_prompt_cannot_dispatch(self):
        flow = self.flow

        def corrected(_):
            flow.rows[-1].update(watched=True, aired_unwatched=False)
            return flow.series.return_value

        flow.series.side_effect = corrected
        flow.picker.return_value = 1
        self.assertEqual(flow.choose(compact=True), 'cancelled')
        flow.picker.assert_called_once()
        self.assertEqual(flow.series.call_count, 3)
        flow.record.assert_called_once()

    def test_invalid_compact_mode_spends_approval_before_sharing_title(self):
        flow = self.flow
        self.assertEqual(flow.choose(compact=1), 'stale')
        self.assertEqual(flow.choose(), 'stale')
        flow.local.assert_not_called()
        flow.picker.assert_not_called()
        flow.record.assert_called_once()

    def test_correct_range_once_then_return_to_the_selected_successor(self):
        flow = self.flow
        flow.picker.side_effect = [0, ('range', 1), 9]
        self.assertEqual(flow.choose(compact=True), 'accepted')
        self.assertEqual([call.args[0][0] for call in flow.picker.call_args_list],
                         ['Sources 1–10', 'Source 1 (MKV)', 'Source 11 (MKV)'])
        flow.local.assert_called_once_with(tagged.NEXT)
        flow.prompt.assert_called_once_with(tagged.NEXT)
        self.assertEqual(flow.series.call_count, 5)
        self.assertEqual(flow.record.call_count, 2)
        self.assertEqual(flow.record.call_args.args[0], self.files[-1]['fixture'])
        tags = flow.start()
        self.assertNotEqual(tags, flow.tags)
        self.assertEqual(flow.widget.capture('onPlayBackStopped', origins=tags)(), tagged.EventResult.ACCEPTED)
        read = Mock(return_value=tagged.view(tagged.NEXT, 201, flow.current))
        self.assertEqual(flow.widget.take_focus(read, origins=tags), 0)
        read.assert_called_once_with(*tagged.TARGET)

    def test_corrected_singleton_needs_a_fresh_choice_and_back_spends_approval(self):
        flow = self.flow
        del self.files[11:]
        flow.picker.side_effect = [0, ('range', 1), -1]
        self.assertEqual(flow.choose(compact=True), 'cancelled')
        self.assertEqual(flow.picker.call_args.args[0], ('Source 11 (MKV)',))
        self.assertEqual(flow.choose(), 'stale')
        self.assertEqual(flow.series.call_count, 4)
        flow.local.assert_called_once_with(tagged.NEXT)
        flow.record.assert_called_once()

    def test_lost_grant_during_correction_blocks_replacement_menu(self):
        flow = self.flow

        def change(_):
            if flow.picker.call_count == 1:
                return 1
            self.files[0]['authorized'] = False
            return ('range', 0)

        flow.picker.side_effect = change
        self.assertEqual(flow.choose(compact=True), 'cancelled')
        self.assertEqual(flow.picker.call_count, 2)
        self.assertEqual(flow.series.call_count, 3)
        flow.record.assert_called_once()

    def test_series_revision_before_corrected_menu_cancels_without_disclosure(self):
        flow = self.flow

        def correct(_):
            if flow.series.call_count == 4:
                flow.rows[-1].update(watched=True, aired_unwatched=False)
            return flow.series.return_value

        flow.series.side_effect = correct
        flow.picker.side_effect = [1, ('range', 0)]
        self.assertEqual(flow.choose(compact=True), 'cancelled')
        self.assertEqual(flow.picker.call_count, 2)
        self.assertEqual(flow.series.call_count, 4)
        flow.record.assert_called_once()

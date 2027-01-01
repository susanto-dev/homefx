"""Back before a saved Video Next reader sees the successor's identity."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_next_choice as personal
import test_widget_tagged_local as start
import test_widget_tagged_next as tagged


class NextProgressTests(TestCase):
    def approved(self, fixture):
        flow = fixture()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        flow.approve()
        return flow

    def test_personal_back_skips_reader_and_spends_approval(self):
        flow = self.approved(personal.WidgetNextChoiceTests)
        case = flow.case
        progress = Mock(return_value=False)
        status = case.review.choose_next(case.handle, flow.origin, requested=True, local=flow.local,
                                         picker=flow.picker, before_group=progress)
        self.assertEqual(status, 'cancelled')
        progress.assert_called_once_with('local')
        self.assertEqual(flow.choose(), 'unavailable')
        flow.local.assert_not_called()
        flow.picker.assert_not_called()
        self.assertEqual(case.source.waits_ns, {})
        self.assertEqual(case.source.recorded, (personal.fixture.FILE,))
        self.assertEqual(case.read.call_count, 2)

    def test_personal_continue_rechecks_then_still_requires_a_file(self):
        flow = self.approved(personal.WidgetNextChoiceTests)
        case = flow.case
        progress = Mock(return_value=True)
        status = case.review.choose_next(case.handle, flow.origin, requested=True, local=flow.local,
                                         picker=flow.picker, before_group=progress, compact=True)
        self.assertEqual(status, 'accepted')
        progress.assert_called_once_with('local')
        flow.local.assert_called_once_with(personal.fixture.NEXT)
        flow.picker.assert_called_once()
        self.assertEqual(case.read.call_count, 3)
        self.assertEqual(case.source.recorded, (personal.fixture.FILE, personal.SECOND))

    def test_personal_correction_during_progress_prevents_disclosure(self):
        flow = self.approved(personal.WidgetNextChoiceTests)
        case = flow.case

        def correct(_):
            case.rows[-1].update(watched=True, aired_unwatched=False)
            return True

        status = case.review.choose_next(case.handle, flow.origin, requested=True, local=flow.local,
                                         picker=flow.picker, before_group=correct)
        self.assertEqual(status, 'cancelled')
        self.assertEqual(flow.choose(), 'unavailable')
        flow.local.assert_not_called()
        flow.picker.assert_not_called()
        self.assertEqual(case.read.call_count, 2)

    def test_tagged_back_blocks_reentry_and_spends_approval(self):
        flow = self.approved(tagged.TaggedNextWidgetTests)
        nested = []

        def back(group):
            nested.append((group, flow.choose()))
            return None

        self.assertEqual(flow.choose(before_group=back), 'cancelled')
        self.assertEqual(nested, [('local', 'busy')])
        self.assertEqual(flow.choose(), 'stale')
        flow.local.assert_not_called()
        flow.picker.assert_not_called()
        flow.record.assert_called_once()
        self.assertEqual(flow.series.call_count, 2)
        # Back came before the tagged recorder reserved a new selection.
        read = Mock(return_value=tagged.view(tagged.CURRENT, 103, flow.previous))
        self.assertEqual(flow.widget.take_focus(read, origins=flow.tags), 0)
        self.assertIsNone(flow.widget.take_focus(read, origins=flow.tags))
        read.assert_called_once_with(*tagged.ROUTE)

    def test_tagged_lost_successor_before_read_does_not_spend_a_series_read(self):
        flow = self.approved(tagged.TaggedNextWidgetTests)

        def withdraw(_):
            flow.current.return_value = 'changed'
            return True

        self.assertEqual(flow.choose(before_group=withdraw), 'stale')
        flow.local.assert_not_called()
        flow.picker.assert_not_called()
        self.assertEqual(flow.series.call_count, 2)

    def test_tagged_continue_preserves_cross_season_confirmation(self):
        flow = self.approved(tagged.TaggedNextWidgetTests)
        progress = Mock(return_value=True)
        self.assertEqual(flow.choose(before_group=progress), 'accepted')
        progress.assert_called_once_with('local')
        flow.local.assert_called_once_with(tagged.NEXT)
        flow.picker.assert_called_once_with(('Source 1 (MKV)',))
        self.assertEqual(flow.series.call_count, 3)
        self.assertEqual(flow.record.call_args.args[0], tagged.SECOND)

    def test_initial_tagged_movie_back_or_lost_view_skips_read(self):
        case = start.TaggedWidgetTests()
        self.addCleanup(case.doCleanups)
        case.setUp()

        def withdraw(_):
            case.preferences.clear_all()
            return True

        for response in (lambda _: False, withdraw):
            progress = Mock(side_effect=response)
            status = case.widget.discover(case.movie, requested=True, local=case.local, picker=case.picker,
                                          before_group=progress)
            self.assertEqual(status, 'cancelled')
            progress.assert_called_once_with('local')
        case.local.assert_not_called()
        case.record.assert_not_called()
        case.picker.assert_not_called()

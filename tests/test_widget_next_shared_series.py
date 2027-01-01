"""Reuse verified rows within one saved Next journey, never a prior native projection."""
from unittest import TestCase
from unittest.mock import call, patch

import test_widget_tagged_next as tagged
from tools import native_session, widget_next


class SharedSeriesNextTests(TestCase):
    def setUp(self):
        self.case = case = tagged.TaggedNextWidgetTests()
        self.addCleanup(case.doCleanups)
        case.setUp()

    def test_long_series_keeps_three_independent_native_views_and_one_widget_reconciliation(self):
        case = self.case
        case.rows.extend(tagged.row(dict(tagged.NEXT, season=3, episode=n), False, 1000 + n)
                         for n in range(1, 4999))
        case.finish()
        with (patch.object(widget_next, 'reconcile_snapshot', wraps=widget_next.reconcile_snapshot) as view,
              patch.object(native_session, 'reconcile_snapshot', wraps=native_session.reconcile_snapshot) as native):
            self.assertEqual(case.offer(), ('watched', False, True))
            case.local.assert_not_called()
            case.record.assert_called_once()
            self.assertEqual(case.choose(), 'accepted')
        self.assertEqual((view.call_count, native.call_count, case.revision.call_count), (1, 3, 15))
        self.assertEqual(case.series.call_args_list, [call(22)] * 3)
        projections = [entry.args[3] for entry in native.call_args_list]
        self.assertEqual(len({id(items[-1]) for items in projections}), 3)
        self.assertTrue(all(len(items) == 5000 and items[-1] is not case.rows[-1] for items in projections))
        case.prompt.assert_called_once_with(tagged.NEXT)
        case.picker.assert_called_once()
        self.assertEqual(case.record.call_args.args[0], tagged.SECOND)

    def test_successor_correction_inside_second_read_stops_before_any_new_choice(self):
        case = self.case
        case.finish()

        def read(_):
            if case.series.call_count == 2:
                case.rows[-1]['trakt_id'] = 202
            return case.series.return_value

        case.series.side_effect = read
        self.assertEqual(case.offer(), ('watched', False, False))
        self.assertEqual(case.series.call_count, 2)
        case.prompt.assert_called_once()
        self.assertEqual(case.choose(), 'stale')
        case.local.assert_not_called()
        case.record.assert_called_once()

    def test_new_projection_omits_removed_optional_fields_and_ignores_mutated_prior_copy(self):
        case = self.case
        first = case.following._after_policy(22, case.exclusive)
        self.assertIn('last_played', first[0])
        first[0].clear()
        del case.rows[0]['last_played']
        case.rows[0]['title'] = 'Private display title'
        second = case.following._after_policy(22, case.exclusive)
        self.assertEqual(second[0]['trakt_id'], 103)
        self.assertNotIn('title', second[0])
        self.assertNotIn('last_played', second[0])
        self.assertEqual(case.series.call_count, 2)

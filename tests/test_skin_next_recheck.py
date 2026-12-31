"""A confirmed Next episode needs live evidence, without another details panel."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

import test_skin_saved_next as saved
from tools import skin_next, skin_progress


class NextRecheckTests(TestCase):
    def open(self, **options):
        case = saved.SavedNextTests()
        self.addCleanup(case.doCleanups)
        case.open(**options)
        return case

    def test_only_confirmation_draws_details_while_source_selection_keeps_live_reads(self):
        for search in (False, True):
            with self.subTest(search=search):
                case = self.open(search=search)
                name = 'search_panel' if search else 'details_panel'
                reconcile = skin_progress.reconcile_snapshot
                with (patch.object(skin_next, name, wraps=getattr(skin_next, name)) as render,
                      patch.object(skin_progress, 'reconcile_snapshot', wraps=reconcile) as series):
                    self.assertTrue(case.choose())
                    self.assertEqual(case.request()[0], 'accepted')
                render.assert_called_once()
                case.confirm.assert_called_once()
                case.case.read.assert_called_once_with(case.case.video.ref)
                self.assertEqual((case.full.call_count, series.call_count), (7, 18))

    def test_earlier_gap_opened_by_last_shutdown_probe_blocks_source_access(self):
        case = self.open(search=True)
        armed = False
        changes = []

        def read():
            nonlocal armed
            armed = True
            return case.full.return_value

        def cancelled():
            if armed and not changes:
                case.full.return_value.series[0].update(watched=False, aired_unwatched=True)
                changes.append(True)
            return False

        case.video._source._cancelled = cancelled
        self.assertTrue(case.choose())
        case.full.side_effect = read
        self.assertNotEqual(case.request()[0], 'accepted')
        self.assertEqual(changes, [True])
        case.reader.assert_not_called()
        self.assertEqual(case.video._source.recorded, ())

    def test_replacement_restored_during_shutdown_still_requires_new_confirmation(self):
        case = self.open()
        successor = case.full.return_value.series[-1]
        original = successor['trakt_id']

        def replace_after_confirmation(_):
            successor['trakt_id'] = 500
            return True

        def cancelled():
            if case.full.call_count == 2:
                successor['trakt_id'] = original
            return False

        case.confirm.side_effect = replace_after_confirmation
        case.video._source._cancelled = cancelled
        self.assertFalse(case.choose())
        case.confirm.assert_called_once()
        self.assertEqual(case.full.call_count, 2)
        case.reader.assert_not_called()

    def test_invalid_series_cannot_be_restored_by_the_shutdown_probe(self):
        for change in ('foreign', 'duplicate', 'earlier_gap'):
            with self.subTest(change=change):
                case = self.open()
                original = case.full.return_value.series
                series = [item.copy() for item in original]
                case.full.return_value = replace(case.full.return_value, series=series)

                def confirm(_):
                    if change == 'foreign':
                        series[-1]['show_id'] = 999
                    elif change == 'duplicate':
                        series.append(series[-1].copy())
                    else:
                        series[0].update(watched=False, aired_unwatched=True)
                    return True

                def restore():
                    if case.full.call_count == 2:
                        series[:] = original
                    return False

                case.confirm.side_effect = confirm
                case.video._source._cancelled = restore
                self.assertFalse(case.choose())
                self.assertEqual(case.full.call_count, 2)
                self.assertNotEqual(case.request()[0], 'accepted')
                case.reader.assert_not_called()
                self.assertEqual(case.video._source.recorded, ())

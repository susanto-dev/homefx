"""Compare saved Next across mutable and replace-only synthetic series."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_saved_next as saved
from test_native_series import row
from test_skin_source import SECOND
from tools.skin_episodes import EpisodeIndex, trakt_views


class SavedNextIndexTests(TestCase):
    def open(self, **options):
        case = saved.SavedNextTests()
        self.addCleanup(case.doCleanups)
        case.open(**options)
        index = EpisodeIndex(*case.case.scope, case.identity['show_trakt_id'])
        return case, index, case.full.return_value

    def test_confirm_to_recording_checks_five_thousand_rows_once_per_publication(self):
        reads = []
        for indexed in (False, True):
            with self.subTest(indexed=indexed):
                case, index, view = self.open()
                extras = [row(dict(case.identity, episode=n), True, 100 + n) for n in range(3, 5000)]
                large = replace(view, series=extras[::-1] + view.series)
                self.assertEqual(len(large.series), 5000)
                read = Mock(return_value=large)
                with patch.object(trakt_views, '_regular_progress', wraps=trakt_views._regular_progress) as validate:
                    if indexed:
                        self.assertTrue(index.publish(large))
                        read.side_effect = index
                    self.assertTrue(case.choose(series=read))
                    self.assertEqual(case.confirm.call_args.args[0].progress, 'Next · S2E1')
                    self.assertEqual(case.video._source.recorded, ())
                    self.assertEqual(case.request()[0], 'accepted')
                self.assertEqual(case.video._source.recorded, (SECOND,))
                reads.append(read.call_count)
                self.assertGreater(read.call_count, 2)
                passes = sum(len(call.args[0]) == 5000 for call in validate.call_args_list)
                if indexed:
                    self.assertEqual(passes, 1)
                else:
                    self.assertGreaterEqual(passes, read.call_count)
        self.assertEqual(reads[0], reads[1])

    def test_earlier_unwatched_or_missing_completed_episode_vetoes_known_pair(self):
        for change in ('earlier', 'missing', 'replacement'):
            with self.subTest(change=change):
                case, index, view = self.open()
                if change == 'earlier':
                    view.series[0].update(watched=False, aired_unwatched=True)
                elif change == 'missing':
                    del view.series[1]
                else:
                    view.series[1].update(trakt_id=999, id='trakt:episode:999')
                self.assertTrue(index.publish(view))
                self.assertFalse(case.choose(series=index))
                case.confirm.assert_not_called()

    def test_last_local_probe_cannot_reuse_an_identical_but_superseded_revision(self):
        case, index, view = self.open()
        self.assertTrue(index.publish(view))
        self.assertTrue(case.choose(series=index))
        episode = case.remote._episode
        refresh = Mock(side_effect=lambda: index.publish(view))
        self.assertIsNone(episode.identity(case.remote._rows, episode._details, final_check=refresh))
        refresh.assert_called_once()
        self.assertEqual(case.request()[0], 'invalid')
        case.reader.assert_not_called()

    def test_search_picker_cannot_keep_a_withdrawn_corrected_or_replaced_next(self):
        for change in ('withdraw', 'watched', 'replacement', 'activity', 'pending'):
            with self.subTest(change=change):
                case, index, view = self.open(search=True)
                self.assertTrue(index.publish(view))
                self.assertTrue(case.choose(series=index))
                changes = []

                def correct(_):
                    if change == 'withdraw':
                        index.withdraw()
                    elif change == 'activity':
                        case.activity.return_value = None
                    elif change == 'pending':
                        changes.append(case.reporting._deliver(4, lambda: True, lambda: False, lambda: True))
                    else:
                        if change == 'watched':
                            view.series[-1].update(watched=True, aired_unwatched=False)
                        else:
                            view.series[-1].update(trakt_id=999)
                        changes.append(index.publish(view))
                    return 0

                case.prompt.side_effect = correct
                self.assertNotEqual(case.request()[0], 'accepted')
                case.prompt.assert_called_once()
                if change in ('watched', 'replacement'):
                    self.assertEqual(changes, [True])
                if change == 'pending':
                    self.assertEqual(changes, ['pending'])
                self.assertEqual(case.video._source.recorded, ())
                self.assertEqual(case.tabs.press('back'), case.card)

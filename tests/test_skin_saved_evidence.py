"""Saved startup evidence must survive callbacks and match both on-disk revisions."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import test_local_restart as video
import test_local_retirement as retirement
import test_skin_local_episode as shows
import test_skin_local_progress as movies
from tools.resume_choice import Activity
from tools.skin_local_progress import _saved_evidence
from tools.skin_next import choose_next
from tools.skin_progress import ProgressSnapshot
from tools.skin_typing import TypingSearch


class SavedEvidenceTests(TestCase):
    def open(self, *, series=False):
        case = self.case = shows.SavedEpisodeProgressTests() if series else movies.SavedMovieProgressTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.options = dict(episode=case.episode if series else None, list_id=None, home_scope=lambda: case.scope,
                            snapshot=case.video.preferences.widget_snapshot, read_list=case.read, grant=case.grant,
                            edition=video.CUT, duration=7200, as_of=movies.LATER, read_trakt=None)
        return case

    def evidence(self, **changes):
        case = self.case
        with case.home.rows._dialog_lock:
            return _saved_evidence(case.home, case.selection, case.restart, **dict(self.options, **changes))

    def test_same_position_cannot_mask_layout_or_unrelated_journal_replacement(self):
        case = self.open(series=True)
        first = self.evidence()
        progress, fixture, episode_id, stamp, current = first
        self.assertEqual((progress.local.position, fixture, episode_id),
                         (127, video.FILE, case.snapshot.series[1]['trakt_id']))
        self.assertEqual(self.evidence()[:4], first[:4])
        self.assertTrue(current())
        case.home.save()
        self.assertFalse(current())
        second = self.evidence()
        self.assertEqual(first[:3], second[:3])
        self.assertNotEqual(stamp, second[3])
        case.video.start()
        case.video.stop()
        self.assertTrue(case.video.save())
        self.assertFalse(second[4]())
        third = self.evidence()
        self.assertEqual(second[:3], third[:3])
        self.assertNotEqual(second[3], third[3])

    def test_final_veto_rechecks_retained_episode_without_another_reader(self):
        case = self.open(series=True)
        current = self.evidence()[4]
        case.series.reset_mock()
        case.read.reset_mock()
        self.assertTrue(current())
        case.snapshot.series[1].update(trakt_id=99, id='trakt:episode:99')
        self.assertFalse(current())
        case.series.assert_not_called()
        case.read.assert_not_called()

    def test_final_veto_keeps_both_ids_for_a_confirmed_successor(self):
        case = self.open(series=True)
        series = case.snapshot.series
        series[0].update(watched=True, aired_unwatched=False)
        first = dict(case.origin.identity, episode=1)
        watched = Activity(*case.scope, first, video.CUT, 7200, video.NOW, None, True, completed=True)
        read = Mock(return_value=ProgressSnapshot(*case.scope, first, video.CUT, 7200, video.NOW, local=watched,
                                                  successor=case.origin.identity, series=series))
        choice = choose_next(case.home.rows, case.selection, read, lambda _: True)
        current = self.evidence(episode=choice)[4]
        read.reset_mock()
        self.assertTrue(current())
        series[0].update(trakt_id=99, id='trakt:episode:99')
        self.assertFalse(current())
        read.assert_not_called()

    def test_final_veto_discards_a_failed_library_guard(self):
        case = self.open()
        current = self.evidence()[4]
        case.video.store.disconnect()
        self.assertFalse(current())

    def test_retirement_supplies_completion_without_recovering_a_position(self):
        case = self.open()
        review = retirement.LocalRetirementTests()
        review.data = case.video
        review.finish()
        self.assertTrue(review.retire())
        progress = self.evidence()[0]
        self.assertTrue(progress.local.completed)
        self.assertIsNone(progress.local.position)
        self.assertIsNone(progress.trakt)
        self.assertEqual(case.view(as_of=movies.LATER), movies.DENIED)

    def test_rewind_during_list_probe_requires_a_fresh_read(self):
        case = self.open()
        changed = []

        def rewind(ref):
            case.video.start(position=50)
            case.video.stop()
            changed.append(case.video.save(movies.LATER))
            return case.read(ref)

        probe = Mock(return_value=None)
        self.assertIsNone(self.evidence(read_list=rewind, read_trakt=probe))
        self.assertEqual(changed, [True])
        probe.assert_not_called()
        self.assertEqual(self.evidence()[0].local.position, 50)

    def test_only_search_needs_an_explicit_positive_saved_pin(self):
        case = self.open()
        self.assertIsNone(self.evidence(list_id=1))
        rows = case.home.rows
        tab = TypingSearch(rows)
        tab.edit(402, 'movie')
        case.selection = tab.flush().select(rows, 'movie', 10)
        for invalid in (None, True, 1.0, 0, -1, 2):
            self.assertIsNone(self.evidence(list_id=invalid))
        case.read.assert_not_called()
        self.assertEqual(self.evidence(list_id=1)[0].local.position, 127)

    def test_local_checkpoint_required_before_any_activity_and_both_probes_must_validate(self):
        case = self.open()
        pause = case.activity()
        probe = Mock(side_effect=[pause, replace(pause, verified=1)])
        self.assertIsNone(self.evidence(edition='other', read_trakt=probe))
        probe.assert_not_called()
        self.assertIsNone(self.evidence(read_trakt=probe))
        self.assertEqual(probe.call_count, 2)

    def test_last_activity_read_can_replace_the_episode_at_the_same_coordinates(self):
        case = self.open(series=True)
        record = case.snapshot.series[1]
        self.assertEqual(self.evidence()[2], record['trakt_id'])

        def probe():
            if read.call_count == 2:
                record.update(trakt_id=99, id='trakt:episode:99')

        read = Mock(side_effect=probe)
        self.assertIsNone(self.evidence(read_trakt=read))
        self.assertEqual(record['trakt_id'], 99)

    def test_last_activity_read_can_withdraw_video_access_or_grant(self):
        for withdraw in ('video', 'grant'):
            with self.subTest(withdraw=withdraw):
                case = self.open()
                changes = []

                def probe():
                    if read.call_count == 2:
                        if withdraw == 'video':
                            case.video.store.disconnect()
                        else:
                            case.grant.update(authorized=False)
                        changes.append(withdraw)
                    return case.activity()

                read = Mock(side_effect=probe)
                self.assertIsNone(self.evidence(read_trakt=read))
                self.assertEqual(changes, [withdraw])

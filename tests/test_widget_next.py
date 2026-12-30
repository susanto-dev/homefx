"""The saved episode and the proposed successor both need stable provider IDs."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import Mock, call, patch

from test_native_next import NEXT
from test_native_playback import EPISODE, FIXTURE, RecordingPlayer
from test_native_selection import source
from test_native_series import row
from tools.episode_origin import EpisodeOrigin
from tools.native_playback import PlaybackResult
from tools.native_session import RecordingSession
from tools.widget_next import WidgetNext, WidgetSeries
from tools import widget_next


NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
SHOW = EPISODE['show_trakt_id']


class WidgetNextTests(TestCase):
    def setUp(self):
        self.guard = Mock(return_value=None)
        original = dict(row(EPISODE, False, 31), id='trakt:episode:31', show_trakt_id=SHOW)
        view = dict(items=[original], guard=self.guard, unsupported_count=0)
        self.origin = EpisodeOrigin(('a' * 64, 'b' * 64, 2, 'aired_unwatched'), view, 0)
        self.series_guard = Mock(return_value=None)
        self.completed = row(EPISODE, True, 31)
        self.following = row(NEXT, False, 32)
        self.snapshot = WidgetSeries(4, NOW, [self.following, self.completed], self.series_guard)
        self.read = Mock(return_value=self.snapshot)
        self.proposal = WidgetNext(self.origin, 4, NEXT, 32, self.read)

    def offer(self, confirm):
        player = RecordingPlayer()
        session = RecordingSession(player, 4, lambda: False, lambda: 4)
        self.assertEqual(session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0,
                                        origin=self.origin), PlaybackResult.ACCEPTED)
        for event in ('onAVStarted', 'onPlayBackEnded'):
            session.callbacks.callback(event)()
        approved = session.offer_from_series(session.current, self.proposal.successor, self.proposal.rows, confirm)
        self.assertEqual(player.items, [FIXTURE])
        return approved

    def test_cross_season_approval_rechecks_and_never_starts_the_successor(self):
        self.read.assert_not_called()
        prompt = Mock(return_value=True)
        self.assertTrue(self.offer(prompt))
        prompt.assert_called_once_with(NEXT)
        self.assertEqual(self.read.call_args_list, [call(SHOW), call(SHOW)])
        self.assertEqual(self.series_guard.call_count, 2)

    def test_mutating_detached_fields_cannot_change_the_proposal(self):
        following = dict(NEXT)
        proposal = WidgetNext(self.origin, 4, following, 32, self.read)
        following.clear()
        proposal.successor.clear()
        self.following['private'] = ['sensitive']
        detached = proposal.rows(SHOW)
        self.assertNotIn('private', detached[0])
        detached[0].clear()
        self.assertEqual(proposal.rows(SHOW)[0]['trakt_id'], 32)
        self.assertEqual(proposal.successor, NEXT)

    def test_late_pair_still_rechecks_the_first_of_5000_after_confirmation(self):
        rows = self.snapshot.rows
        rows[:] = [row(dict(EPISODE, season=1, episode=n), True, 100 + n)
                   for n in range(1, 4999)] + [self.completed, self.following]
        for item in rows:
            item.update(id=f"trakt:episode:{item['trakt_id']}", show_trakt_id=SHOW,
                        title='Synthetic episode', playable=False)

        def correct_first(_):
            rows[0].update(watched=False, aired_unwatched=True)
            return True

        self.assertFalse(self.offer(correct_first))
        self.assertEqual(self.read.call_args_list, [call(SHOW), call(SHOW)])
        self.assertFalse(self.proposal.retained())

    def test_detached_rows_keep_optional_evidence_without_display_metadata(self):
        del self.completed['last_played']
        self.following.update(id='trakt:episode:32', last_played=NOW, progress=12)
        expected = [dict(item) for item in self.snapshot.rows]
        for item in self.snapshot.rows:
            item.update(show_trakt_id=SHOW, title='Synthetic episode', playable=False)
        self.assertEqual(self.proposal.rows(SHOW), expected)
        del self.completed['progress']
        self.assertIsNone(self.proposal.rows(SHOW))
        self.assertFalse(self.proposal.retained())

    def test_original_id_replacement_before_first_read_prevents_prompt(self):
        self.completed['trakt_id'] = 33
        prompt = Mock()
        self.assertFalse(self.offer(prompt))
        prompt.assert_not_called()

    def test_successor_replacement_in_prompt_cannot_be_approved_or_retried(self):
        def confirm(_):
            self.following['trakt_id'] = 33
            return True
        self.assertFalse(self.offer(confirm))
        self.following['trakt_id'] = 32
        self.assertIsNone(self.proposal.rows(SHOW))
        self.assertEqual(self.read.call_count, 2)

    def test_final_list_guard_changes_show_without_changing_episode_id(self):
        def replace_show():
            self.following['show_trakt_id'] = SHOW + 1
        self.guard.side_effect = lambda: replace_show() if self.read.called else None
        self.assertIsNone(self.proposal.rows(SHOW))

    def test_ambiguous_or_outdated_series_never_establishes_a_relationship(self):
        for snapshot in (replace(self.snapshot, generation=4.0), replace(self.snapshot, generation=5),
                         replace(self.snapshot, as_of=NOW.replace(year=2025)),
                         replace(self.snapshot, rows=[self.completed, dict(self.following, watched=None)]),
                         replace(self.snapshot, rows=self.snapshot.rows + [row(dict(EPISODE, episode=1), False, 30)]),
                         replace(self.snapshot, rows=[self.completed, dict(self.following, id='trakt:episode:37')]),
                         replace(self.snapshot, guard=lambda: False), RuntimeError('private')):
            with self.subTest(snapshot=type(snapshot)):
                proposal = WidgetNext(self.origin, 4, NEXT, 32, Mock(side_effect=[snapshot]))
                self.assertIsNone(proposal.rows(SHOW))

    def test_origin_loss_or_wrong_show_blocks_data_access(self):
        self.assertIsNone(self.proposal.rows(SHOW + 1))
        self.guard.side_effect = RuntimeError('private')
        self.assertIsNone(WidgetNext(self.origin, 4, NEXT, 32, self.read).rows(SHOW))
        self.read.assert_not_called()

    def test_explicit_regular_successor_required(self):
        for following, ident in ((None, 32), (dict(NEXT, show_trakt_id=90), 32),
                                  (NEXT, 32.0), (NEXT, 31), (EPISODE, 32)):
            with self.assertRaises(ValueError):
                WidgetNext(self.origin, 4, following, ident, self.read)
        self.read.assert_not_called()

    def test_retention_veto_is_local_and_does_not_replace_a_fresh_read(self):
        self.assertFalse(self.proposal.retained())
        self.assertTrue(self.proposal.rows(SHOW))
        self.guard.reset_mock()
        self.series_guard.reset_mock()
        self.assertTrue(self.proposal.retained())
        self.following['trakt_id'] = 33
        self.assertFalse(self.proposal.retained())
        self.following['trakt_id'] = 32
        self.assertFalse(self.proposal.retained())
        self.assertIsNone(self.proposal.rows(SHOW))
        self.read.assert_called_once_with(SHOW)
        self.guard.assert_not_called()
        self.assertEqual(self.series_guard.call_count, 2)

    def test_retained_checks_the_last_row_even_after_finding_both_episodes(self):
        rows = self.snapshot.rows
        rows.extend(row(dict(NEXT, season=4, episode=n), False, 100 + n) for n in range(1, 4999))
        last = rows[-1]
        for change in (dict(trakt_id=rows[-2]['trakt_id']), dict(episode=rows[-2]['episode']),
                       dict(show_trakt_id=SHOW + 1), dict(release_at=NOW.replace(year=2027)),
                       dict(progress=float('nan'))):
            with self.subTest(change=change):
                rows[-1] = last
                read = Mock(return_value=self.snapshot)
                proposal = WidgetNext(self.origin, 4, NEXT, 32, read)
                self.assertEqual(len(proposal.rows(SHOW)), 5000)
                for _ in range(3):
                    self.assertTrue(proposal.retained())
                rows[-1] = dict(last, **change)
                self.assertFalse(proposal.retained())
                rows[-1] = last
                self.assertFalse(proposal.retained())
                read.assert_called_once_with(SHOW)

    def test_revision_loss_without_row_changes_retires_the_proposal(self):
        self.assertTrue(self.proposal.rows(SHOW))
        self.series_guard.return_value = False
        self.assertFalse(self.proposal.retained())
        self.series_guard.return_value = None
        self.assertFalse(self.proposal.retained())
        self.assertIsNone(self.proposal.rows(SHOW))
        self.read.assert_called_once_with(SHOW)

    def test_revision_is_sampled_after_the_last_origin_interaction(self):
        def withdraw():
            if self.read.called:
                self.series_guard.return_value = False
        self.guard.side_effect = withdraw
        self.assertIsNone(self.proposal.rows(SHOW))
        self.read.assert_called_once_with(SHOW)

    def test_repeated_veto_checks_reuse_only_unchanged_evidence_and_still_read_fresh(self):
        with patch.object(widget_next, 'reconcile_snapshot', wraps=widget_next.reconcile_snapshot) as check:
            shown = self.proposal.rows(SHOW)
            for _ in range(3):
                self.assertTrue(self.proposal.retained())
            baseline = check.call_count
            self.following['title'] = 'Display change'
            self.assertTrue(self.proposal.retained())
            self.assertEqual(check.call_count, baseline)
            self.following['progress'] = 40
            self.assertTrue(self.proposal.retained())
            self.assertEqual(check.call_count, baseline + 1)
            self.assertTrue(self.proposal.retained())
            fresh = self.proposal.rows(SHOW)
            self.assertEqual(self.read.call_args_list, [call(SHOW), call(SHOW)])
            self.assertEqual(self.series_guard.call_count, 8)
            self.assertEqual((shown[0]['progress'], fresh[0]['progress']), (0, 40))
            self.assertNotIn('title', fresh[0])

    def test_equal_values_cannot_disguise_invalid_replacements_between_veto_checks(self):
        elsewhere = self.following['release_at'].astimezone(timezone(timedelta(hours=1)))
        for change in (dict(watched=0), dict(episode=1.0), dict(release_at=elsewhere),
                       dict(id=None), dict(show_trakt_id=None), dict(progress=False), dict(playable=0)):
            with self.subTest(change=change):
                snapshot = replace(self.snapshot, rows=[self.following.copy(), self.completed.copy()])
                proposal = WidgetNext(self.origin, 4, NEXT, 32, lambda _: snapshot)
                self.assertTrue(proposal.rows(SHOW))
                for _ in range(3):
                    self.assertTrue(proposal.retained())
                snapshot.rows[0].update(change)
                self.assertFalse(proposal.retained())
                self.assertFalse(proposal.retained())

    def test_revision_loss_after_repeated_checks_prevents_reuse(self):
        self.assertTrue(self.proposal.rows(SHOW))
        for _ in range(3):
            self.assertTrue(self.proposal.retained())
        self.series_guard.return_value = False
        self.assertFalse(self.proposal.retained())
        self.assertIsNone(self.proposal.rows(SHOW))

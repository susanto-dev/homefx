"""A verified tagged completion may retire one older saved Video pause."""
from datetime import timedelta
import json
from unittest import TestCase
from unittest.mock import Mock, patch

import test_trakt_episode_filter as episodes
from test_widget_tagged_restart import ACCOUNT, FILE, NOW, STOP, Recording
from widget_fixtures import WidgetDirectoryFixture
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.local_restart import LocalRestart
from tools.native_playback import EventResult
from tools.reporting_restart import ReportingRestart
from tools.resume_choice import Activity
from tools.source_handoff import LocalFixture
from tools.widget_local import WidgetLocal
from tools.widget_local_review import WidgetLocalReview


NS = 1_000_000_000


class TaggedRetirementTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.scope = ACCOUNT, 4
        self.origin = ListOrigin(self.ref, self.library.widget_list(self.ref), 0)
        self.old = self.pause(75, STOP)
        self.exclusive = Mock(return_value=True)
        self.unmodified = Mock(return_value=True)
        self.reply = Mock(return_value='scrobble')
        self.calls.clear()

    def pause(self, position, at):
        recording = Recording(self, self.origin)
        recording.position.return_value = position
        self.assertEqual(recording.widget.sample(origins=recording.tags), EventResult.ACCEPTED)
        self.assertEqual(recording.stop()(), EventResult.ACCEPTED)
        self.assertTrue(recording.save(at))
        return recording

    def start(self, duration=900):
        self.local = LocalRestart(self.profile, lambda: self.scope)
        self.record = Mock(return_value=None)
        self.position = 0
        fixture = LocalFixture(self.record, lambda: FILE, lambda: self.position, lambda: duration)
        self.widget = WidgetLocal(4, lambda: self.abort, lambda: 4, local_fixture=fixture,
                                  account=ACCOUNT, restart=self.local)
        self.review = WidgetLocalReview(self.widget, exclusive=self.exclusive,
                                        unmodified=self.unmodified, outcome=self.reply)
        rows = [dict(identity=self.origin.identity, generation=4, authorized=True, fixture=FILE)]
        self.assertEqual(self.widget.discover(self.origin, requested=True, local=lambda _: rows,
                                              picker=lambda *_: 0), 'accepted')
        self.tags = (self.record.call_args.args[1],)
        self.assertEqual(self.widget.capture('onAVStarted', at_ns=0, origins=self.tags)(), EventResult.ACCEPTED)
        self.assertEqual(self.review.report(origins=self.tags), ('recorded', None))

    def sample(self, position, *, seek=False):
        self.position = position
        self.assertEqual(self.widget.sample(at_ns=position * NS, origins=self.tags, seek=seek), EventResult.ACCEPTED)

    def finish(self, *, seek=False, duration=900):
        self.start(duration)
        self.sample(0)
        self.sample(840, seek=seek)
        self.assertEqual(self.widget.capture('onPlayBackStopped', origins=self.tags)(), EventResult.ACCEPTED)

    def report(self, **changes):
        defaults = dict(origins=self.tags, edition='cut', at=NOW)
        return self.review.report(**dict(defaults, **changes))

    def assert_pause(self, position=75):
        checkpoint = LocalRestart(self.profile, lambda: (ACCOUNT, 4))
        activity = checkpoint.read(ACCOUNT, 4, self.origin.identity, FILE, 'cut')
        if position is None:
            self.assertIsNone(activity)
        else:
            self.assertEqual(activity.position, position)

    def test_legacy_completion_still_blocks_delayed_stop_after_another_movie_is_saved(self):
        self.items.insert(1, {'type': 'movie', 'movie': {'ids': {'trakt': 11}, 'title': 'Second'}})
        first = self.origin
        self.finish()
        self.assertEqual(self.report(), ('watched', True))
        path = self.local._path
        legacy = json.loads(path.read_text())[1][0][1]
        self.assertEqual(legacy[0], 'v1-retired')
        path.write_text(json.dumps(legacy))
        self.origin = ListOrigin(self.ref, self.reopen().widget_list(self.ref), 1)
        self.pause(215, NOW + timedelta(seconds=1))
        self.pause(120, NOW + timedelta(seconds=2))
        self.assertFalse(self.old.save(STOP))
        self.assertFalse(self.old.save(NOW))
        self.assert_pause(120)
        self.origin = first
        self.assert_pause(None)
        self.pause(55, NOW + timedelta(seconds=3))
        self.assert_pause(55)

    def test_second_movie_reopens_after_first_completes_and_old_callback_arrives(self):
        self.items.insert(1, {'type': 'movie', 'movie': {'ids': {'trakt': 11}, 'title': 'Second'}})
        first = self.origin
        self.origin = ListOrigin(self.ref, self.reopen().widget_list(self.ref), 1)
        second = self.pause(215, STOP + timedelta(seconds=20))
        self.assertEqual(Recording(self, self.origin).decide(), ('resume', 215))
        self.origin = first
        self.assertEqual(Recording(self, first).decide(), ('resume', 75))
        self.finish()
        self.assertEqual(self.report(), ('watched', True))
        self.assertFalse(self.old.save(STOP + timedelta(seconds=10)))
        self.assert_pause(None)
        self.items.reverse()
        other = ListOrigin(self.ref, self.reopen().widget_list(self.ref), 1)
        self.assertEqual(other.identity, second.origin.identity)
        self.assertEqual(Recording(self, other).decide(), ('resume', 215))

    def test_measured_start_over_retires_one_pause_before_return_and_blocks_late_save(self):
        self.start()
        self.assertEqual(self.widget.resume(edition='cut', duration=900, as_of=NOW, origins=self.tags,
                                            prompt=lambda *_: 'beginning'), ('beginning', None))
        self.assertTrue(self.widget.observe_landing(0, origins=self.tags))
        self.sample(840)
        end = self.widget.capture('onPlayBackEnded', origins=self.tags)
        self.assertEqual(self.report(), ('stale', None))
        self.reply.assert_not_called()
        self.assertEqual(end(), EventResult.ACCEPTED)
        for tags in ((), self.old.tags, self.tags * 2):
            self.assertEqual(self.report(origins=tags), ('stale', None))
        self.reply.assert_not_called()
        self.assertEqual(self.report(), ('watched', True))
        self.assertEqual(self.report(), ('duplicate', None))
        self.reply.assert_called_once()
        title, generation, attempt, sample = self.reply.call_args.args
        self.assertEqual((title, generation, attempt, sample.position), (self.origin.identity, 4, 1, 840))
        self.assertFalse(self.old.save())
        self.assert_pause(None)
        self.assertEqual(self.calls, [])
        self.items.reverse()
        self.assertEqual(self.widget.take_focus(self.reopen().widget_list, origins=self.tags), 1)
        reopened = Recording(self, ListOrigin(self.ref, self.reopen().widget_list(self.ref), 1))
        self.assertNotEqual(reopened.decide()[0], 'resume')
        reopened.prompt.assert_not_called()

    def test_verified_rewatch_after_completion_can_land_then_save_its_own_stop(self):
        self.finish()
        self.assertEqual(self.report(), ('watched', True))
        saved = self.local._path.read_bytes()
        replay = Recording(self, self.origin)
        later = NOW + timedelta(minutes=5)
        progress = Activity(ACCOUNT, 4, self.origin.identity, 'cut', 900, later, 40, True)
        probe = Mock(return_value=progress)
        replay.restart.read = Mock(wraps=replay.restart.read)
        self.assertEqual(replay.decide(as_of=later, read_trakt=probe), ('resume', 40))
        replay.prompt.assert_called_once()
        choice, actions, times = replay.prompt.call_args.args
        self.assertEqual((choice.state, choice.options, actions, times),
                         ('suggest', (('trakt', 40),), ('beginning', 'cancel'), (('trakt', later),)))
        replay.position.assert_not_called()
        replay.position.return_value = 40
        self.assertTrue(replay.land())
        self.assertFalse(replay.land())
        self.assertEqual((replay.restart.read.call_count, probe.call_count), (6, 6))
        self.assertEqual(self.local._path.read_bytes(), saved)
        self.assert_pause(None)
        self.assertEqual(replay.subtitle(), 'selected')
        replay.track.assert_called_once_with(1, replay.tags[0])
        replay.position.return_value = 55
        self.assertEqual(replay.widget.sample(origins=replay.tags), EventResult.ACCEPTED)
        self.assertEqual(replay.stop()(), EventResult.ACCEPTED)
        self.assertTrue(replay.save(later + timedelta(seconds=15)))
        self.assertFalse(self.old.save(STOP))
        self.assert_pause(55)
        self.reply.assert_called_once()
        self.assertEqual(self.calls, [])

    def test_completion_suppresses_older_progress_and_ties_require_a_choice(self):
        self.finish()
        self.assertEqual(self.report(), ('watched', True))
        for stamp in (STOP, NOW, None):
            with self.subTest(stamp=stamp):
                replay = Recording(self, self.origin)
                progress = Activity(ACCOUNT, 4, self.origin.identity, 'cut', 900, stamp, 40, True)
                replay.prompt.return_value = 'cancel'
                result = replay.decide(read_trakt=lambda: progress)
                if stamp == STOP:
                    self.assertEqual(result, ('completed', None))
                    replay.prompt.assert_not_called()
                else:
                    self.assertEqual(result, ('cancelled', None))
                    choice = replay.prompt.call_args.args[0]
                    self.assertEqual((choice.state, choice.options), ('ask', (('trakt', 40),)))
                self.assertFalse(replay.land())
                self.assert_pause(None)

    def test_rewatch_cannot_take_over_a_newer_stop_before_landing(self):
        self.finish()
        self.assertEqual(self.report(), ('watched', True))
        replay = Recording(self, self.origin)
        later = NOW + timedelta(minutes=5)
        progress = Activity(ACCOUNT, 4, self.origin.identity, 'cut', 900, later, 40, True)
        self.assertEqual(replay.decide(as_of=later, read_trakt=lambda: progress), ('resume', 40))
        self.pause(25, later + timedelta(seconds=1))
        self.assertFalse(replay.land())
        replay.position.assert_not_called()
        self.assert_pause(25)

    def test_confirmed_partial_stop_cannot_recreate_its_own_pause(self):
        self.finish()
        self.assertEqual(self.report(), ('watched', True))
        self.assertFalse(self.widget.save_stop(edition='cut', at=NOW + timedelta(seconds=1), origins=self.tags))
        self.assert_pause(None)

    def test_seek_to_same_position_never_reaches_outcome(self):
        self.finish(seek=True)
        self.assertEqual(self.report(), ('unverified', None))
        self.reply.assert_not_called()
        self.assert_pause()

    def test_resuming_at_offset_does_not_supply_unobserved_prefix(self):
        self.start()
        self.assertEqual(self.widget.resume(edition='cut', duration=900, as_of=NOW,
                                            prompt=lambda *_: 0, origins=self.tags), ('resume', 75))
        self.position = 75
        self.assertTrue(self.widget.observe_landing(0, origins=self.tags))
        self.sample(840)
        self.assertEqual(self.widget.capture('onPlayBackEnded', origins=self.tags)(), EventResult.ACCEPTED)
        self.assertEqual(self.report(), ('unverified', None))
        self.reply.assert_not_called()
        self.assert_pause()

    def test_pause_response_preserves_position(self):
        self.finish()
        self.reply.return_value = 'pause'
        self.assertEqual(self.report(), ('resume', None))
        self.reply.assert_called_once()
        self.assert_pause()

    def test_pending_response_survives_reopen_and_suppresses_another_submission(self):
        self.finish()
        self.reply.side_effect = TimeoutError('synthetic lost reply')
        self.assertEqual(self.report(), ('pending', None))
        self.reply.side_effect = None
        self.finish()
        self.assertEqual(self.report(), ('pending', None))
        self.reply.assert_called_once()
        self.assertEqual(ReportingRestart(self.profile, lambda: self.scope).recovery(), 'pending')
        self.assert_pause()

    def test_newer_rewind_during_response_survives_older_completion(self):
        self.finish()
        nested = []

        def rewind(*_):
            nested.append((self.report(), self.widget.take_focus(self.reopen().widget_list, origins=self.tags)))
            self.pause(35, NOW + timedelta(seconds=1))
            return 'scrobble'

        self.reply.side_effect = rewind
        self.assertEqual(self.report(), ('watched', False))
        self.assertEqual(nested, [(('busy', None), None)])
        self.assert_pause(35)
        self.reply.assert_called_once()

    def test_wrong_edition_duration_and_tied_time_are_not_newer_matching_completions(self):
        for duration, changes in ((900, dict(edition='other')), (1000, {}), (900, dict(at=STOP))):
            with self.subTest(duration=duration, changes=changes):
                self.finish(duration=duration)
                self.assertEqual(self.report(**changes), ('watched', False))
                self.assert_pause()

    def test_replaced_account_during_reply_keeps_pause_and_pending_marker(self):
        self.finish()

        def switch(*_):
            self.scope = 'synthetic-b', 4
            return 'scrobble'

        self.reply.side_effect = switch
        self.assertEqual(self.report(), ('pending', None))
        self.scope = ACCOUNT, 4
        self.assertEqual(ReportingRestart(self.profile, lambda: self.scope).recovery(), 'pending')
        self.assert_pause()

    def test_correction_before_response_prevents_submission(self):
        self.finish()
        self.unmodified.return_value = False
        self.assertEqual(self.report(), ('unverified', None))
        self.reply.assert_not_called()
        self.assert_pause()

    def test_deselected_view_or_consumed_return_prevents_submission(self):
        self.finish()
        self.assertEqual(self.widget.take_focus(self.reopen().widget_list, origins=self.tags), 0)
        self.assertEqual(self.report(), ('stale', None))
        self.finish()
        self.preferences.clear_all()
        self.assertEqual(self.report(), ('stale', None))
        self.reply.assert_not_called()
        self.assert_pause()

    def test_replacement_episode_at_same_coordinates_cannot_retire_previous_id(self):
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        route = data.ref, data.item, 1, 'aired_unwatched'
        self.origin = EpisodeOrigin(route, data.library.widget_episodes(*route), 0)
        original = self.origin.identity
        episode_id = data.episodes[2]['ids']['trakt']
        self.pause(60, STOP + timedelta(seconds=1))
        data.episodes[2]['ids']['trakt'] += 100
        data.library.clear()
        self.origin = EpisodeOrigin(route, data.library.widget_episodes(*route), 0)
        self.assertEqual(self.origin.identity, original)
        self.finish()
        self.assertEqual(self.report(), ('watched', False))
        saved = self.local.read(ACCOUNT, 4, original, FILE, 'cut', episode_id=episode_id)
        self.assertEqual(saved.position, 60)

    def test_competing_reporter_blocks_submission(self):
        self.finish()
        self.exclusive.return_value = False
        self.assertEqual(self.report(), ('stale', None))
        self.reply.assert_not_called()
        self.assert_pause()

    def test_correction_during_local_transaction_blocks_retirement_without_replay(self):
        self.finish()
        transact = self.local._transaction

        def correct(action):
            self.unmodified.return_value = False
            return transact(action)

        with patch.object(self.local, '_transaction', side_effect=correct):
            self.assertEqual(self.report(), ('watched', False))
        self.assertEqual(self.report(), ('duplicate', None))
        self.reply.assert_called_once()
        self.assert_pause()

    def test_failed_local_commit_never_repeats_confirmed_submission(self):
        self.finish()
        with patch.object(self.local, '_save', side_effect=OSError) as write:
            self.assertEqual(self.report(), ('watched', False))
            self.assertEqual(self.report(), ('duplicate', None))
            write.assert_called_once()
        self.reply.assert_called_once()
        self.assert_pause()

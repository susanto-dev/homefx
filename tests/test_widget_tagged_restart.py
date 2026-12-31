"""Reopen a measured Video stop on an independently tagged local recorder."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, call

import test_trakt_episode_filter as episodes
from test_widget_tagged_local import FILE
from widget_fixtures import WidgetDirectoryFixture
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.local_restart import LocalRestart
from tools.native_playback import EventResult
from tools.source_handoff import LocalFixture
from tools.widget_local import WidgetLocal
from tools.widget_source import WidgetSource


ACCOUNT = 'synthetic-a'
STOP = datetime(2026, 11, 13, 18, tzinfo=timezone.utc)
NOW = STOP + timedelta(minutes=20)
STALE = ('stale', None)


class Recording:
    def __init__(self, case, origin, *, file=FILE):
        self.origin = origin
        self.restart = LocalRestart(case.profile, lambda: case.scope)
        self.record = Mock(return_value=None)
        self.file = Mock(return_value=file)
        self.position = Mock(return_value=75)
        self.duration = Mock(return_value=900)
        self.track = Mock(return_value=None)
        self.visibility = Mock(return_value=None)
        self.picker = Mock(return_value=1)
        self.prompt = Mock(return_value=0)
        fixture = LocalFixture(self.record, self.file, self.position, self.duration,
                               lambda: ['eng', 'eng', 'private label'], self.track, self.visibility)
        self.widget = WidgetLocal(4, lambda: case.abort, lambda: 4, local_fixture=fixture,
                                  account=ACCOUNT, restart=self.restart)
        self.reader = Mock(return_value=[dict(identity=origin.identity, authorized=True, generation=4, fixture=file)])
        case.assertEqual(self.choose(), 'accepted')
        self.tags = (self.record.call_args.args[1],)
        case.assertEqual(self.widget.capture('onAVStarted', origins=self.tags, at_ns=0)(), EventResult.ACCEPTED)

    def choose(self):
        return self.widget.discover(self.origin, requested=True, local=self.reader, picker=lambda *_: 0)

    def save(self, at=STOP):
        return self.widget.save_stop(edition='cut', at=at, origins=self.tags)

    def decide(self, **changes):
        options = dict(edition='cut', duration=900, as_of=NOW, prompt=self.prompt, origins=self.tags)
        return self.widget.resume(**dict(options, **changes))

    def land(self):
        return self.widget.observe_landing(1, origins=self.tags)

    def subtitle(self):
        return self.widget.select_subtitle(self.picker, requested=True, preferred='eng', origins=self.tags)

    def stop(self):
        return self.widget.capture('onPlayBackStopped', origins=self.tags)


class TaggedRestartTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.scope = ACCOUNT, 4

    def reopen_movie(self, **kwargs):
        return Recording(self, ListOrigin(self.ref, self.reopen().widget_list(self.ref), 0), **kwargs)

    def write(self, recording, *, at=STOP, position=75):
        recording.position.return_value = position
        self.assertEqual(recording.widget.sample(origins=recording.tags), EventResult.ACCEPTED)
        stop = recording.stop()
        self.assertFalse(recording.save(at))
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertTrue(recording.save(at))

    def restart(self):
        self.write(self.reopen_movie())
        return self.reopen_movie()

    def test_saved_movie_reopens_with_explicit_offset_track_and_one_reordered_return(self):
        first = self.reopen_movie()
        self.write(first)
        saved = Path(self.profile, 'simulated-local-stop.json').read_text()
        for private in (ACCOUNT, FILE, self.ref, 'cut', 'trakt_id'):
            self.assertNotIn(private, saved)
        self.assertEqual(first.widget.take_focus(self.reopen().widget_list, origins=first.tags), 0)
        self.assertFalse(first.save())
        second = self.reopen_movie()
        self.calls.clear()
        for foreign in ((), first.tags, first.tags + second.tags):
            self.assertEqual(second.decide(origins=foreign), STALE)
        second.prompt.assert_not_called()
        self.assertEqual(second.decide(), ('resume', 75))
        choice, actions, times = second.prompt.call_args.args
        self.assertEqual((choice.options, actions, times), ((('local', 75),), ('beginning', 'cancel'),
                                                           (('local', STOP),)))
        self.assertFalse(second.widget.observe_landing(1, origins=first.tags))
        second.position.assert_not_called()
        second.duration.assert_not_called()
        self.assertTrue(second.land())
        self.assertFalse(second.land())
        second.position.assert_called_once_with()
        second.duration.assert_called_once_with()
        self.assertEqual(second.widget.select_subtitle(second.picker, requested=False, origins=second.tags), 'ignored')
        second.picker.assert_not_called()
        self.assertEqual(second.subtitle(), 'selected')
        second.picker.assert_called_once_with(('1. eng (preferred)', '2. eng (preferred)', '3. Unknown'))
        second.track.assert_called_once_with(1, second.tags[0])
        self.write(second, at=NOW, position=120)
        self.assertEqual(self.calls, [])
        second.record.assert_called_once()
        self.items.reverse()
        self.assertEqual(second.widget.take_focus(self.reopen().widget_list, origins=second.tags), 1)
        reopened = LocalRestart(self.profile, lambda: self.scope)
        newer = reopened.read(ACCOUNT, 4, second.origin.identity, FILE, 'cut')
        self.assertEqual((newer.at, newer.position), (NOW, 120))

    def test_legacy_measured_stop_reopens_and_cannot_roll_back_new_tagged_pause(self):
        origin = ListOrigin(self.ref, self.library.widget_list(self.ref), 0)
        old = WidgetSource(4, lambda: False, lambda: 4, account=ACCOUNT)
        rows = [dict(identity=origin.identity, generation=4, fixture=FILE, authorized=True)]
        self.assertEqual(old.discover(origin, requested=True, scope='local', picker=lambda *_: 0,
                                      local=lambda _: rows, supplied=None, cloud=None), 'accepted')
        callbacks = old.local_callbacks
        self.assertEqual(callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(callbacks.sample(200, 900)(), EventResult.ACCEPTED)
        self.assertEqual(callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        checkpoint = LocalRestart(self.profile, lambda: self.scope)
        self.assertTrue(checkpoint.save(old, callbacks, edition='cut', at=STOP))
        replay = self.reopen_movie()
        self.assertEqual(replay.decide(), ('resume', 200))
        replay.position.return_value = 200
        self.assertTrue(replay.land())
        self.write(replay, position=160, at=NOW)
        self.assertFalse(checkpoint.save(old, callbacks, edition='cut', at=STOP))
        self.assertEqual(self.reopen_movie().decide(), ('resume', 160))

    def test_discarded_landing_cannot_overwrite_verified_pause(self):
        replay = self.restart()
        self.assertEqual(replay.decide(), ('resume', 75))
        replay.position.return_value = 10
        self.assertFalse(replay.land())
        replay.position.return_value = 75
        self.assertFalse(replay.land())
        replay.position.assert_called_once()
        self.assertEqual(replay.stop()(), EventResult.ACCEPTED)
        self.assertFalse(replay.save(NOW))
        self.assertEqual(self.reopen_movie().decide(), ('resume', 75))

    def test_beginning_requires_zero_and_cancel_does_not_arm_a_landing(self):
        replay = self.restart()
        replay.prompt.return_value = 'cancel'
        self.assertEqual(replay.decide(), ('cancelled', None))
        self.assertFalse(replay.land())
        replay.position.assert_not_called()
        again = self.reopen_movie()
        again.prompt.return_value = 'beginning'
        self.assertEqual(again.decide(), ('beginning', None))
        again.position.return_value = 0
        self.assertTrue(again.land())

    def test_wrong_edition_duration_or_file_cannot_supply_an_offset(self):
        self.write(self.reopen_movie())
        for fixture, options in ((FILE, dict(edition='different')), (FILE, dict(duration=1800)),
                                 ('/homefx-rehearsal/other.mkv', {})):
            with self.subTest(options=options):
                replay = self.reopen_movie(file=fixture)
                self.assertEqual(replay.decide(**options), STALE)
                replay.prompt.assert_not_called()
                self.assertFalse(replay.land())

    def test_newer_stop_during_prompt_vetoes_decision(self):
        replay = self.restart()
        writer = self.reopen_movie()
        calls = []

        def rewind(*_):
            calls.append((replay.choose(), replay.subtitle()))
            self.write(writer, at=NOW, position=40)
            return 0

        replay.prompt.side_effect = rewind
        self.assertEqual(replay.decide(), STALE)
        self.assertEqual(calls, [('busy', 'busy')])
        replay.track.assert_not_called()
        self.assertFalse(replay.land())
        self.assertEqual(self.reopen_movie().decide(), ('resume', 40))

    def test_newer_stop_after_prompt_skips_landing_timers(self):
        replay = self.restart()
        self.assertEqual(replay.decide(), ('resume', 75))
        self.write(self.reopen_movie(), at=NOW, position=60)
        self.assertFalse(replay.land())
        replay.position.assert_not_called()
        replay.duration.assert_not_called()

    def test_replay_in_same_recorder_cannot_consult_cold_checkpoint(self):
        replay = self.restart()
        replay.restart.read = Mock(wraps=replay.restart.read)
        self.assertEqual(replay.stop()(), EventResult.ACCEPTED)
        self.assertEqual(replay.choose(), 'accepted')
        tags = (replay.record.call_args.args[1],)
        self.assertEqual(replay.widget.capture('onAVStarted', origins=tags, at_ns=0)(), EventResult.ACCEPTED)
        self.assertEqual(replay.decide(origins=tags), STALE)
        replay.restart.read.assert_not_called()
        replay.prompt.assert_not_called()

    def test_stop_captured_during_resume_prompt_blocks_landing_and_preserves_pause(self):
        replay = self.restart()
        pending = []
        replay.prompt.side_effect = lambda *_: pending.append(replay.stop()) or 0
        self.assertEqual(replay.decide(), STALE)
        self.assertFalse(replay.land())
        replay.position.assert_not_called()
        self.assertEqual(pending.pop()(), EventResult.ACCEPTED)
        self.assertFalse(replay.save(NOW))
        self.assertEqual(self.reopen_movie().decide(), ('resume', 75))

    def test_hide_and_restore_selected_track_while_paused_then_return_to_saved_row(self):
        replay = self.restart()
        widget, tags = replay.widget, replay.tags
        self.assertEqual(replay.decide(), ('resume', 75))
        self.assertTrue(replay.land())
        self.assertEqual(replay.subtitle(), 'selected')
        replay.visibility.assert_not_called()
        self.assertEqual(widget.capture('onPlayBackPaused', origins=tags)(), EventResult.ACCEPTED)
        self.assertEqual(widget.set_subtitle_visibility(False, requested=True, origins=tags), 'recorded')
        nested = []

        def cancel():
            nested.append(widget.set_subtitle_visibility(True, requested=True, origins=tags))
            return 'cancelled'

        search = Mock(side_effect=cancel)
        self.assertEqual(widget.search_subtitles(search, requested=True, origins=tags), 'cancelled')
        search.assert_called_once_with()
        self.assertEqual(nested, ['busy'])
        self.assertEqual(widget.set_subtitle_visibility(True, requested=True, origins=tags), 'recorded')
        self.assertEqual(replay.visibility.call_args_list, [call(False, tags[0]), call(True, tags[0])])
        replay.track.assert_called_once_with(1, tags[0])
        self.assertEqual(widget.capture('onPlayBackResumed', origins=tags)(), EventResult.ACCEPTED)
        replay.position.assert_called_once_with()
        self.assertEqual(replay.stop()(), EventResult.ACCEPTED)
        self.assertEqual(widget.take_focus(self.reopen().widget_list, origins=tags), 0)
        replay.record.assert_called_once()
        replay.reader.assert_called_once()

    def test_only_explicit_visibility_request_closes_resume_window_without_a_seek(self):
        replay = self.restart()
        show = replay.widget.set_subtitle_visibility
        self.assertEqual(show(False, requested=1, origins=replay.tags), 'ignored')
        for value in (None, 0, 1, 'false'):
            self.assertEqual(show(value, requested=True, origins=replay.tags), 'invalid')
        replay.visibility.assert_not_called()
        self.assertEqual(show(False, requested=True, origins=replay.tags), 'recorded')
        replay.visibility.assert_called_once_with(False, replay.tags[0])
        self.assertEqual(replay.decide(), STALE)
        replay.prompt.assert_not_called()
        replay.position.assert_not_called()
        replay.track.assert_not_called()

    def test_stop_in_visibility_recorder_preserves_uncertainty_and_return(self):
        replay = self.reopen_movie()
        pending = []
        replay.visibility.side_effect = lambda *_: pending.append(replay.stop())
        hide = replay.widget.set_subtitle_visibility
        self.assertEqual(hide(False, requested=True, origins=replay.tags), 'uncertain')
        self.assertEqual(hide(False, requested=True, origins=replay.tags), 'stale')
        replay.visibility.assert_called_once_with(False, replay.tags[0])
        self.assertEqual(pending.pop()(), EventResult.ACCEPTED)
        self.assertEqual(replay.widget.take_focus(self.reopen().widget_list, origins=replay.tags), 0)

    def test_visibility_failure_never_reselects_or_retries(self):
        replay = self.reopen_movie()
        replay.visibility.side_effect = TimeoutError('private fixture')
        self.assertEqual(replay.widget.set_subtitle_visibility(True, requested=True, origins=replay.tags),
                         'uncertain')
        replay.visibility.assert_called_once_with(True, replay.tags[0])
        replay.track.assert_not_called()
        replay.record.assert_called_once()

    def test_view_withdrawal_before_landing_blocks_measurement_and_tracks(self):
        replay = self.restart()
        self.assertEqual(replay.decide(), ('resume', 75))
        self.preferences.clear_all()
        self.assertEqual(replay.widget.set_subtitle_visibility(True, requested=True, origins=replay.tags), 'stale')
        replay.visibility.assert_not_called()
        self.assertFalse(replay.land())
        replay.position.assert_not_called()
        self.assertEqual(replay.subtitle(), 'stale')
        replay.picker.assert_not_called()
        replay.track.assert_not_called()

    def test_stop_arriving_in_subtitle_dialog_vetoes_track_and_waits_for_delivery(self):
        replay = self.restart()
        self.assertEqual(replay.decide(), ('resume', 75))
        self.assertTrue(replay.land())
        pending = []
        replay.picker.side_effect = lambda _: pending.append(replay.stop()) or 0
        self.assertEqual(replay.subtitle(), 'stale')
        replay.track.assert_not_called()
        self.assertFalse(replay.save(NOW))
        self.assertEqual(pending.pop()(), EventResult.ACCEPTED)
        self.assertTrue(replay.save(NOW))

    def test_account_replacement_at_same_generation_blocks_restart(self):
        replay = self.restart()
        self.scope = 'synthetic-b', 4
        self.assertEqual(replay.decide(), STALE)
        replay.prompt.assert_not_called()
        self.assertEqual(replay.subtitle(), 'stale')
        replay.picker.assert_not_called()

    def test_replaced_episode_id_at_same_coordinates_cannot_restore_pause(self):
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        route = data.ref, data.item, 1, 'aired_unwatched'

        def open_episode():
            return Recording(self, EpisodeOrigin(route, data.library.widget_episodes(*route), 0))

        first = open_episode()
        self.write(first)
        self.assertEqual(open_episode().decide(), ('resume', 75))
        data.episodes[2]['ids']['trakt'] += 100
        data.library.clear()
        other = open_episode()
        self.assertEqual(other.origin.identity, first.origin.identity)
        self.assertEqual(other.decide(), STALE)
        other.prompt.assert_not_called()

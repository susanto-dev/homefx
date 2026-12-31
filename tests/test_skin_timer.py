"""A Home or Search manual scrub cannot supply its own stop or prove startup."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_saved_startup as startup
from test_local_restart import CUT, FILE
from test_skin_discovery import MEDIA
from test_skin_local_progress import LATER
from test_skin_source import SECOND, local
from tools.native_playback import EventResult


class SkinTimerTests(TestCase):
    def open(self, *, supplied=False, timers=True, start=True, **options):
        flow = self.flow = startup.SavedStartupTests()
        self.addCleanup(flow.doCleanups)
        flow.open(**options)
        self.video, self.case = flow.video, flow.case
        self.position = Mock(return_value=45)
        self.duration = Mock(return_value=7200)
        readers = dict(position=self.position, duration=self.duration) if timers else {}
        source = (dict(scope='supplied', supplied=lambda title: [local(title, MEDIA)]) if supplied
                  else dict(scope='local', local=lambda title: [local(title, FILE)]))
        status, flow.handle = self.video.request(flow.tabs.active.panel, requested=True, prompt=lambda _: 0,
                                                 **source, **readers)
        self.assertEqual(status, 'accepted')
        self.handle = flow.handle
        if start:
            self.event('onAVStarted')

    def event(self, name):
        self.assertEqual(self.handle.callback(name)(), EventResult.ACCEPTED)

    def save(self, **changes):
        args = dict(self.flow.options, restart=self.case.restart, at=LATER)
        del args['as_of'], args['duration']
        return self.video.save_stop(self.handle, **dict(args, **changes))

    def focus(self):
        self.assertEqual(self.video.take_focus(self.handle), self.flow.card)
        self.assertIsNone(self.video.take_focus(self.handle))

    def seek(self):
        self.assertEqual(self.video.capture_seek(self.handle)(), EventResult.ACCEPTED)

    def sample(self, value):
        self.position.return_value = value
        self.assertEqual(self.video.sample(self.handle), EventResult.ACCEPTED)

    def test_later_home_resume_lands_then_paused_manual_rewind_replaces_saved_position(self):
        self.open(later=True)
        self.assertEqual(self.flow.decide(), ('resume', 127))
        self.position.assert_not_called()
        self.sample(127)
        self.assertTrue(self.video.landing(self.handle, 1))
        self.event('onPlayBackPaused')
        self.seek()
        self.sample(25)
        self.assertFalse(self.video.landing(self.handle, 2))
        self.event('onPlayBackStopped')
        self.assertTrue(self.save())
        self.focus()
        self.assertEqual(self.case.video.load().position, 25)
        self.assertEqual((self.position.call_count, self.duration.call_count), (2, 2))

    def test_search_episode_queued_scrub_invalidates_startup_and_saves_only_after_timer(self):
        self.open(series=True, search=True, start=False)
        start = self.handle.callback('onAVStarted')
        seek = self.video.capture_seek(self.handle)
        self.assertEqual(start(), EventResult.ACCEPTED)
        self.assertEqual(self.flow.decide(), ('stale', None))
        self.case.read.assert_not_called()
        self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
        self.position.assert_not_called()
        self.assertEqual(seek(), EventResult.ACCEPTED)
        self.assertEqual(seek(), EventResult.STALE)
        self.sample(240)
        self.event('onPlayBackStopped')
        self.assertTrue(self.save())
        self.focus()
        saved = self.case.video.reopen_checkpoint()
        item = saved.read(*self.case.scope, self.case.origin.identity, FILE, CUT, episode_id=22)
        self.assertEqual(item.position, 240)
        self.assertEqual((self.position.call_count, self.duration.call_count), (1, 1))
        self.flow.picker.assert_not_called()

    def test_stop_before_seek_measurement_cannot_save_a_previous_sample_or_raw_offset(self):
        for delivered in (False, True):
            with self.subTest(delivered=delivered):
                self.open()
                self.sample(51)
                seek = self.video.capture_seek(self.handle)
                if delivered:
                    self.assertEqual(seek(), EventResult.ACCEPTED)
                self.assertEqual(self.handle.sample(77, 7200)(), EventResult.ACCEPTED)
                self.event('onPlayBackStopped')
                self.assertEqual(seek(), EventResult.STALE)
                self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
                self.assertFalse(self.save())
                self.assertEqual(self.case.restart._path.read_bytes(), self.flow.before)
                self.focus()

    def test_manual_landing_cannot_verify_a_pending_resume_even_at_the_same_offset(self):
        self.open()
        self.assertEqual(self.flow.decide(), ('resume', 127))
        self.seek()
        self.sample(127)
        self.assertFalse(self.video.landing(self.handle, 1))
        self.event('onPlayBackStopped')
        self.assertFalse(self.save(edition='other'))
        self.assertTrue(self.save())
        self.focus()
        self.assertEqual(self.case.video.load().at, LATER)

    def test_changed_duration_cannot_replace_an_unverified_startup(self):
        self.open()
        self.assertEqual(self.flow.decide(), ('resume', 127))
        self.seek()
        self.duration.return_value = 7100
        self.sample(33)
        self.event('onPlayBackStopped')
        self.assertFalse(self.save())
        self.focus()

    def test_second_scrub_during_position_read_waits_for_newest_delivery_and_fresh_pair(self):
        self.open()
        self.seek()
        pending = []

        def again():
            pending.extend([self.video.capture_seek(self.handle), self.video.capture_seek(self.handle)])
            return 100

        self.position.side_effect = again
        self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
        self.duration.assert_not_called()
        self.assertEqual(pending[0](), EventResult.STALE)
        self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
        self.assertEqual(pending[1](), EventResult.ACCEPTED)
        self.position.side_effect = None
        self.sample(21)
        self.event('onPlayBackStopped')
        self.assertTrue(self.save())
        self.assertEqual(self.case.video.load().position, 21)
        self.focus()

    def test_queued_stop_during_timer_pair_blocks_nested_timer_and_stale_save(self):
        self.open()
        self.sample(32)
        self.seek()
        nested = []

        def stop():
            nested.append(self.video.sample(self.handle))
            nested.append(self.handle.callback('onPlayBackStopped')())
            nested.append(self.video.take_focus(self.handle))
            return 7200

        self.duration.side_effect = stop
        self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
        self.assertEqual(nested, [EventResult.BUSY, EventResult.ACCEPTED, None])
        self.assertFalse(self.save())
        self.focus()

    def test_invalid_or_failed_timer_never_clears_scrub_on_an_old_offset(self):
        for bad in (True, 7201, None, OSError('private')):
            with self.subTest(bad=bad):
                self.open()
                self.sample(52)
                self.seek()
                self.position.side_effect = [bad]
                self.assertEqual(self.video.sample(self.handle), EventResult.INVALID)
                self.event('onPlayBackStopped')
                self.assertFalse(self.save())
                self.focus()

    def test_missing_pair_cannot_save_after_scrub_or_prove_resume_by_raw_sample(self):
        self.open(timers=False)
        self.assertEqual(self.flow.decide(), ('resume', 127))
        self.seek()
        self.assertEqual(self.handle.sample(127, 7200)(), EventResult.ACCEPTED)
        self.assertFalse(self.video.landing(self.handle, 1))
        self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
        self.event('onPlayBackStopped')
        self.assertFalse(self.save())
        self.focus()

    def test_previous_tag_and_late_delivery_cannot_interrupt_a_replay_of_the_same_file(self):
        self.open()
        old = self.handle
        delayed = self.video.capture_seek(old)
        self.event('onPlayBackStopped')
        self.focus()
        panel = self.flow.tabs.press('select').panel
        position = Mock(return_value=15)
        status, self.handle = self.video.request(panel, requested=True, scope='local', prompt=lambda _: 0,
                                                 local=lambda title: [local(title, FILE)],
                                                 position=position, duration=lambda: 7200)
        self.assertEqual(status, 'accepted')
        self.event('onAVStarted')
        self.assertEqual(delayed(), EventResult.STALE)
        self.assertEqual(self.video.capture_seek(old)(), EventResult.STALE)
        self.assertEqual(self.video.sample(old), EventResult.STALE)
        self.assertEqual(self.video.sample(self.handle), EventResult.ACCEPTED)
        self.position.assert_not_called()
        self.duration.assert_not_called()
        position.assert_called_once()
        self.event('onPlayBackStopped')
        self.assertTrue(self.save())
        self.assertEqual(self.case.video.load().position, 15)
        self.focus()

    def test_replacing_a_reader_before_the_poll_cannot_measure_the_same_file(self):
        self.open()
        self.seek()
        replacement = Mock(return_value=4)
        self.video._source._recorder.getTime = replacement
        self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
        replacement.assert_not_called()
        self.duration.assert_not_called()
        self.event('onPlayBackStopped')
        self.assertFalse(self.save())
        self.focus()

    def test_a_changed_file_prevents_timer_reads_and_does_not_steal_focus(self):
        self.open()
        self.seek()
        self.video._source._recorder.items.append(SECOND)
        self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
        self.position.assert_not_called()
        self.event('onPlayBackStopped')
        self.assertFalse(self.save())
        self.focus()

    def test_supplied_recording_cannot_use_the_local_timer_or_seek(self):
        self.open(supplied=True)
        self.assertEqual(self.video.capture_seek(self.handle)(), EventResult.STALE)
        self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
        self.position.assert_not_called()
        self.duration.assert_not_called()
        self.event('onPlayBackStopped')
        self.assertFalse(self.save())
        self.focus()

    def test_scrub_on_final_saved_confirmation_vetoes_resume_before_return(self):
        seek = []

        def cancelled():
            if hasattr(self, 'handle') and self.video._source._resume_media is not None and not seek:
                seek.append(self.video.capture_seek(self.handle))
            return False

        self.open(cancelled=cancelled)
        self.assertEqual(self.flow.decide(), ('stale', None))
        self.flow.picker.assert_called_once()
        self.assertEqual(len(seek), 1)
        self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
        self.position.assert_not_called()
        self.assertEqual(seek[0](), EventResult.ACCEPTED)
        self.sample(33)
        self.assertFalse(self.video.landing(self.handle, 1))
        self.event('onPlayBackStopped')
        self.assertTrue(self.save())
        self.focus()
        self.assertEqual(self.case.video.load().position, 33)

    def test_unpaired_timer_refused_before_revealing_title_to_local_reader(self):
        self.open()
        self.event('onPlayBackStopped')
        self.focus()
        panel = self.flow.tabs.press('select').panel
        reader = Mock()
        self.assertEqual(self.video.request(panel, requested=True, scope='local', prompt=self.fail,
                                            local=reader, position=self.position), ('invalid', None))
        reader.assert_not_called()
        self.position.assert_not_called()

    def test_timer_replaced_during_final_probe_cannot_be_saved_even_if_restored(self):
        for previous in (False, True):
            with self.subTest(previous=previous):
                replaced = []
                target = 3 if previous else 2
                armed = False

                def cancel():
                    if armed and not replaced and self.handle._selection._selected._events._sequence == target:
                        recorder = self.video._source._recorder
                        replaced.append(recorder.getTime)
                        recorder.getTime = lambda: 100
                    return False

                self.open(cancelled=cancel)
                armed = True
                if previous:
                    self.sample(45)
                self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
                self.assertEqual(len(replaced), 1)
                self.video._source._recorder.getTime = replaced[0]
                self.event('onPlayBackStopped')
                self.assertFalse(self.save())
                self.assertIsNone(self.handle._selection.stopped_bookmark())
                self.assertEqual(self.case.restart._path.read_bytes(), self.flow.before)
                self.focus()

    def test_stale_pair_at_requested_position_cannot_attest_landing(self):
        replaced = []

        def cancel():
            if (not replaced and hasattr(self, 'handle')
                    and self.handle._selection._selected._events._sequence == 2):
                recorder = self.video._source._recorder
                replaced.append(recorder.getTotalTime)
                recorder.getTotalTime = lambda: 7200
            return False

        self.open(cancelled=cancel)
        self.assertEqual(self.flow.decide(), ('resume', 127))
        self.position.return_value = 127
        self.assertEqual(self.video.sample(self.handle), EventResult.STALE)
        self.video._source._recorder.getTotalTime = replaced[0]
        self.assertFalse(self.video.landing(self.handle, 1))
        self.event('onPlayBackStopped')
        self.assertFalse(self.save())
        self.focus()

    def test_timer_bound_recording_cannot_use_a_raw_sample_as_its_pair(self):
        self.open()
        self.assertEqual(self.flow.decide(), ('resume', 127))
        self.assertEqual(self.handle.sample(127, 7200)(), EventResult.ACCEPTED)
        self.assertFalse(self.video.landing(self.handle, 1))
        self.event('onPlayBackStopped')
        self.assertFalse(self.save())
        self.focus()

    def test_pause_and_resume_preserve_a_verified_timer_position_across_stop(self):
        self.open()
        self.sample(90)
        self.event('onPlayBackPaused')
        self.event('onPlayBackResumed')
        self.event('onPlayBackStopped')
        self.assertTrue(self.save())
        self.assertEqual(self.case.video.load().position, 90)
        self.focus()

    def test_new_timer_pair_recovers_after_unverified_equal_raw_sample(self):
        self.open()
        self.sample(24)
        self.assertEqual(self.handle.sample(24, 7200)(), EventResult.ACCEPTED)
        self.assertIsNone(self.handle._selection.snapshot().position)
        self.sample(55)
        self.event('onPlayBackStopped')
        self.assertTrue(self.save())
        self.assertEqual(self.case.video.load().position, 55)
        self.focus()

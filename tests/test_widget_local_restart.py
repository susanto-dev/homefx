"""Offline local replay with fresh synthetic recorders and a private measured stop."""
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

import test_widget_resume as fixture
from tools.local_restart import LocalRestart
from tools.native_playback import EventResult
from tools.widget_resume import observe_landing, resume_local


STOP = fixture.NOW - timedelta(minutes=15)


class WidgetLocalRestartTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.profile = Path(folder.name)
        self.scope = fixture.ACCOUNT, 4
        self.case = fixture.WidgetResumeTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.stamp = STOP
        self.save(3700)
        self.restart = self.open_checkpoint()
        self.restart.read = Mock(wraps=self.restart.read)

    def tearDown(self):
        self.assertEqual(self.case.calls, [])

    def open_checkpoint(self):
        return LocalRestart(self.profile, lambda: self.scope)

    def save(self, position, *, origin=None):
        # A separate recorder can replace the checkpoint while a dialog
        # or independent landing verification is outstanding.
        writer = fixture.WidgetResumeTests()
        writer.origin = self.case.origin if origin is None else origin
        writer.abort, writer.generation = False, 4
        writer.start()
        writer.sample(position)
        self.assertEqual(writer.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertTrue(self.open_checkpoint().save(writer.menu, writer.handle, edition='cut', at=self.stamp))
        self.stamp += timedelta(seconds=1)

    def reopen(self, **kwargs):
        self.case.start(**kwargs)
        self.case.view = replace(self.case.view, trakt=None)

    def decide(self):
        case = self.case
        return resume_local(case.menu, case.handle, started_ns=0, as_of=case.view.as_of,
                            read=case.read, prompt=case.prompt, restart=self.restart)

    def land(self):
        return observe_landing(self.case.menu, self.case.handle, 1)

    def check_withdrawal(self, boundary):
        self.reopen()
        generation = Mock(return_value=4)
        self.case.menu._current = generation
        probes = []
        read = self.open_checkpoint().read

        def observe(*args, **kwargs):
            probes.append(generation.call_count)
            return read(*args, **kwargs)

        self.restart.read.side_effect = observe
        self.case.prompt.side_effect = lambda *_: probes.append(generation.call_count) or 0
        self.assertEqual(self.decide(), ('resume', 3700))
        probes.append(generation.call_count)
        target = probes[boundary]
        probes.clear()
        self.reopen()
        generation.reset_mock()

        def withdraw():
            if generation.call_count == target:
                self.case.preferences.save(fixture.ACCOUNT, [])
            return 4

        generation.side_effect = withdraw
        self.case.menu._current = generation
        self.assertEqual(self.decide(), fixture.STALE)
        self.assertLessEqual(len(probes), boundary)

    def test_withdrawal_before_second_checkpoint(self):
        self.check_withdrawal(1)

    def test_withdrawal_before_restart_prompt(self):
        self.check_withdrawal(2)

    def test_withdrawal_before_final_checkpoint(self):
        self.check_withdrawal(4)

    def test_withdrawal_before_restart_decision(self):
        self.check_withdrawal(5)

    def test_final_view_probe_cannot_replace_verified_stop(self):
        other = fixture.WidgetResumeTests()
        self.addCleanup(other.doCleanups)
        other.setUp()
        self.reopen()
        guard = self.case.origin._guard

        def rewind():
            guard()
            if self.restart.read.call_count == 2:
                self.case.origin._guard = guard
                self.save(3200, origin=other.origin)

        self.case.origin._guard = rewind
        self.assertEqual(self.decide(), fixture.STALE)
        self.case.prompt.assert_not_called()

    def test_replaced_recorder_cannot_overwrite_original_pause(self):
        from test_widget_completion import swap_recorder
        self.reopen()
        self.case.sample(3100)
        self.assertEqual(self.case.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        swap_recorder(self.case.menu)
        self.assertFalse(self.open_checkpoint().save(self.case.menu, self.case.handle, edition='cut', at=self.stamp))
        self.reopen()
        self.assertEqual(self.decide(), ('resume', 3700))

    def test_reopened_position_needs_consent_and_independent_matching_sample(self):
        self.reopen()
        self.assertEqual(self.decide(), ('resume', 3700))
        choice, _, times = self.case.prompt.call_args.args
        self.assertEqual(choice.options, (('local', 3700),))
        self.assertEqual(times, (('local', STOP),))
        self.assertIsNone(self.case.menu._menu._local.current.snapshot().position)
        self.assertEqual(self.restart.read.call_count, 4)
        self.case.sample(3700)
        self.assertTrue(self.land())
        self.assertFalse(self.land())
        self.assertEqual(self.restart.read.call_count, 6)
        self.assertEqual(self.case.menu.recorded, (fixture.FILE,))

    def test_rejects_injected_progress_and_live_predecessor_before_checkpoint_read(self):
        self.case.start()
        supplied = self.case.view.trakt
        self.assertEqual(self.decide(), fixture.STALE)
        self.reopen()
        self.case.view = replace(self.case.view, local=supplied)
        self.assertEqual(self.decide(), fixture.STALE)
        self.case.replay()
        self.case.view = replace(self.case.view, local=None, trakt=None)
        self.assertEqual(self.decide(), fixture.STALE)
        self.restart.read.assert_not_called()
        self.case.prompt.assert_not_called()

    def test_different_file_duration_edition_or_future_stop_never_prompts(self):
        self.reopen(fixture='/homefx-rehearsal/two.mkv')
        self.assertEqual(self.decide(), fixture.STALE)
        for change in (dict(duration=7201), dict(edition='other'), dict(as_of=STOP - timedelta(seconds=1))):
            self.reopen()
            self.case.view = replace(self.case.view, **change)
            self.assertEqual(self.decide(), fixture.STALE)
        self.case.prompt.assert_not_called()

    def test_independent_stop_before_prompt_hides_superseded_position(self):
        other = fixture.WidgetResumeTests()
        self.addCleanup(other.doCleanups)
        other.setUp()
        self.reopen()
        guard = self.case.origin._guard
        changed = []

        def replace_stop():
            guard()
            if self.restart.read.called and not changed:
                self.save(3200, origin=other.origin)
                changed.append(True)

        self.case.origin._guard = replace_stop
        self.assertEqual(self.decide(), fixture.STALE)
        self.assertEqual(changed, [True])
        self.assertEqual(self.decide(), fixture.STALE)
        self.case.prompt.assert_not_called()
        self.reopen()
        self.assertEqual(self.decide(), ('resume', 3200))
        self.case.prompt.assert_called_once()

    def test_changed_stop_during_confirmation_withdraws_answer(self):
        self.reopen()
        nested = []

        def change(*_):
            nested.append(self.decide())
            self.save(3100)
            return 0

        self.case.prompt.side_effect = change
        self.assertEqual(self.decide(), fixture.STALE)
        self.assertEqual(nested, [fixture.STALE])
        self.assertEqual(self.restart.read.call_count, 3)
        self.case.sample(3700)
        self.assertFalse(self.land())

    def test_changed_checkpoint_rejects_landing_once_even_after_restoration(self):
        self.reopen()
        self.assertEqual(self.decide(), ('resume', 3700))
        self.save(3200)
        self.case.sample(3700)
        self.assertFalse(self.land())
        self.save(3700)
        self.assertFalse(self.land())
        self.assertEqual(self.restart.read.call_count, 5)

    def test_replaced_account_or_queued_stop_cannot_expose_position(self):
        self.reopen()
        self.scope = 'synthetic-b', 4
        self.assertEqual(self.decide(), fixture.STALE)
        self.scope = fixture.ACCOUNT, 4
        self.reopen()
        read = self.open_checkpoint().read

        def interrupted(*args, **kwargs):
            activity = read(*args, **kwargs)
            self.case.handle.callback('onPlayBackStopped')
            return activity

        self.restart.read.side_effect = interrupted
        self.assertEqual(self.decide(), fixture.STALE)
        self.assertTrue(self.case.handle.terminal_captured)
        self.case.prompt.assert_not_called()

    def _stop_during_final_checkpoint_read(self, deliver):
        self.reopen()
        read = self.open_checkpoint().read
        results = []

        def interrupted(*args, **kwargs):
            activity = read(*args, **kwargs)
            if self.restart.read.call_count == 2:
                stop = self.case.handle.callback('onPlayBackStopped')
                if deliver:
                    results.append(stop())
            return activity

        self.restart.read.side_effect = interrupted
        self.assertEqual(self.decide(), fixture.STALE)
        self.assertTrue(self.case.handle.terminal_captured)
        self.assertEqual(results, [EventResult.ACCEPTED] if deliver else [])
        self.case.prompt.assert_not_called()

    def test_queued_stop_during_final_checkpoint_read_hides_position(self):
        self._stop_during_final_checkpoint_read(False)

    def test_delivered_stop_during_final_checkpoint_read_hides_position(self):
        self._stop_during_final_checkpoint_read(True)

    def test_changed_file_during_final_checkpoint_read_hides_position(self):
        self.reopen()
        read = self.open_checkpoint().read
        other = '/homefx-rehearsal/other.mkv'

        def switch(*args, **kwargs):
            activity = read(*args, **kwargs)
            if self.restart.read.call_count == 2:
                self.case.menu._local.items[-1] = other
            return activity

        self.restart.read.side_effect = switch
        self.assertEqual(self.decide(), fixture.STALE)
        self.assertEqual(self.case.menu.recorded, (other,))
        self.case.prompt.assert_not_called()

    def test_released_view_during_final_checkpoint_read_hides_position(self):
        self.reopen()
        read = self.open_checkpoint().read

        def release(*args, **kwargs):
            activity = read(*args, **kwargs)
            if self.restart.read.call_count == 2:
                self.case.menu._return = None
            return activity

        self.restart.read.side_effect = release
        self.assertEqual(self.decide(), fixture.STALE)
        self.assertIsNone(self.case.menu._return)
        self.case.prompt.assert_not_called()

    def test_owner_lost_during_final_checkpoint_read_hides_position(self):
        self.reopen()
        read = self.open_checkpoint().read

        def switch(*args, **kwargs):
            activity = read(*args, **kwargs)
            if self.restart.read.call_count == 2:
                self.scope = 'synthetic-b', 4
            return activity

        self.restart.read.side_effect = switch
        self.assertEqual(self.decide(), fixture.STALE)
        self.assertEqual(self.scope, ('synthetic-b', 4))
        self.case.prompt.assert_not_called()

    def test_final_origin_probe_switches_checkpoint_owner(self):
        self.reopen()
        self.assertEqual(self.decide(), ('resume', 3700))
        self.case.sample(3700)
        guard = self.case.origin._guard
        probes = []

        def switch():
            guard()
            if self.restart.read.call_count == 5:
                probes.append(True)
                if len(probes) == 2:
                    self.scope = 'synthetic-b', 4

        self.case.origin._guard = switch
        self.assertFalse(self.land())
        self.assertEqual(len(probes), 2)

    def test_public_resume_cannot_inject_an_unverified_offset(self):
        self.case.start()
        with self.assertRaises(TypeError):
            self.case.menu._menu.resume_local(self.case.handle, started_ns=0, as_of=fixture.NOW,
                                              read=self.case.read, prompt=self.case.prompt,
                                              restart_read=lambda: self.case.view.trakt)
        self.case.prompt.assert_not_called()

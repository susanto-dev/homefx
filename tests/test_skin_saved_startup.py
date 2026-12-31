"""A reopened Video checkpoint on the first local Home or Search recording."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import test_skin_remote_saved as saved
from test_local_restart import ACCOUNT, CUT, FILE, NOW
from test_skin_local_progress import LATER
from test_skin_source import SECOND, local
from tools.native_playback import EventResult
from tools.restart_progress import TraktProgress
from tools.resume_choice import Activity
from tools.skin_playlists import Title
from tools.skin_tabs import SkinTabs


STALE = ('stale', None)


class SavedStartupTests(TestCase):
    def open(self, *, search=False, series=False, later=False, cancelled=None):
        fixture = saved.SavedHomeRemoteTests()
        self.addCleanup(fixture.doCleanups)
        self.case = fixture.open(series=series, later=later)
        self.tabs = fixture.tabs if cancelled is None else SkinTabs(self.case.home, cancelled=cancelled)
        self.video = self.tabs.video
        self.options = fixture.options.copy()
        self.before = self.case.restart._path.read_bytes()
        self.picker = Mock(return_value=0)
        if search:
            self.options['list_id'] = 1
            for key in ('right', 'right', 'down'):
                self.tabs.press(key)
            self.tabs.active.edit(403 if series else 402, 'Series' if series else 'movie')
            self.card = self.tabs.active.flush()
        elif later:
            for key in ('select', 'right', 'down', *(['right'] * 21)):
                self.card = self.tabs.press(key)
        else:
            self.card = self.tabs.press('down')
            if series:
                self.card = self.tabs.press('right')
        panel = self.tabs.press('select').panel
        if series:
            self.assertTrue(self.tabs.active.choose_episode(panel, self.case.series, lambda _: 1))

    def request(self, path=FILE):
        source = Mock(return_value=0)
        status, self.handle = self.video.request(self.tabs.active.panel, requested=True, scope='local',
                                                 local=lambda title: [local(title, path)], prompt=source)
        self.assertEqual(status, 'accepted')
        source.assert_called_once()
        self.picker.assert_not_called()

    def start(self, path=FILE):
        self.request(path)
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.picker.assert_not_called()

    def decide(self, **changes):
        return self.video.saved_startup(self.handle, restart=self.case.restart, started_ns=0, picker=self.picker,
                                        **dict(self.options, **changes))

    def land(self, position):
        self.assertEqual(self.handle.sequence, 1)
        self.assertEqual(self.handle.sample(position, 7200)(), EventResult.ACCEPTED)
        self.assertTrue(self.video.landing(self.handle, 1))
        self.assertFalse(self.video.landing(self.handle, 2))

    def stop(self):
        stop = self.handle.callback('onPlayBackStopped')
        self.assertIsNone(self.video.take_focus(self.handle))
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertEqual(self.video.take_focus(self.handle), self.card)
        self.assertIsNone(self.video.take_focus(self.handle))
        self.assertEqual(self.case.restart._path.read_bytes(), self.before)

    def test_home_later_page_requires_source_then_av_then_picker_and_independent_sample(self):
        self.open(later=True)
        self.assertEqual((self.card.control, self.card.window.page, self.card.card), (202, 2, 1))
        remote = self.tabs.active
        panel = remote.saved_details(remote.panel, self.case.home, self.case.restart, **self.options).panel
        self.assertEqual(panel.progress, 'Resume at 2:07 · Local')
        self.case.read.reset_mock()
        self.assertEqual(self.video.request(panel, requested=False, prompt=self.fail), ('ignored', None))
        self.request()
        self.assertEqual(self.decide(), STALE)
        self.case.read.assert_not_called()
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.picker.assert_not_called()
        self.case.read.assert_not_called()
        self.assertEqual(self.decide(), ('resume', 127))
        menu, = self.picker.call_args.args
        self.assertEqual(menu.rows, ('Resume at 2:07 · Local · 2026-12-29 00:00:00 UTC',
                                     'Start from beginning', 'Cancel'))
        self.land(127)
        self.stop()

    def test_search_first_attempt_starts_over_and_restores_query_filter_and_card(self):
        self.open(search=True)
        local_card = self.tabs.press('back')
        action = self.tabs.press('down')
        results = (Title('movie', 11, 'Other movie'), Title('movie', 10, 'Movie alias'))
        self.tabs.press('select', fixture=results)
        self.card = self.tabs.press('right')
        self.assertEqual((self.card.source, self.card.query, self.card.control, self.card.card),
                         ('trakt', 'movie', 402, 1))
        self.assertEqual(self.tabs.press('select').panel.title, 'Movie alias')
        self.case.read.assert_not_called()
        self.start()
        self.assertEqual(self.decide(list_id=None), STALE)
        self.case.read.assert_not_called()
        self.picker.assert_not_called()
        self.picker.side_effect = lambda menu: menu.rows.index('Start from beginning')
        self.assertEqual(self.decide(), ('beginning', None))
        self.land(0)
        self.stop()
        self.assertEqual(self.tabs.press('back'), action)
        self.assertEqual(self.tabs.press('up'), local_card)

    def test_search_episode_rewatch_after_completion_offers_only_the_newer_rewind(self):
        self.open(search=True, series=True)
        self.start()
        pause = Activity(*self.case.scope, self.case.origin.identity, CUT, 7200, LATER, 40, True)
        done = replace(pause, at=NOW + (LATER - NOW) / 2, position=None, completed=True)
        pair = TraktProgress(pause, done, self.case.snapshot.series[1]['trakt_id'])
        self.assertEqual(self.decide(as_of=LATER, read_trakt=lambda: pair), ('resume', 40))
        menu, = self.picker.call_args.args
        self.assertEqual(menu.rows, ('Resume at 0:40 · Trakt · 2026-12-29 00:01:00 UTC',
                                     'Start from beginning', 'Cancel'))
        self.land(40)
        self.stop()

    def test_home_episode_uses_the_chosen_local_stop_and_returns_to_the_show(self):
        self.open(series=True)
        self.assertEqual(self.card.card, 1)
        self.start()
        self.assertEqual(self.decide(), ('resume', 127))
        self.land(127)
        self.stop()

    def test_home_episode_requires_matching_episode_id_even_for_the_same_coordinates(self):
        self.open(series=True)
        self.start()
        pause = Activity(*self.case.scope, self.case.origin.identity, CUT, 7200, LATER, 40, True)
        done = replace(pause, at=NOW, position=None, completed=True)
        pair = TraktProgress(pause, done, self.case.snapshot.series[1]['trakt_id'] + 1)
        probe = Mock(return_value=pair)
        self.assertEqual(self.decide(as_of=LATER, read_trakt=probe), STALE)
        self.assertTrue(probe.called)
        self.picker.assert_not_called()
        self.stop()

    def test_home_episode_replaced_after_dispatch_cannot_use_the_old_stop(self):
        self.open(series=True)
        self.start()
        self.case.snapshot.series[1].update(trakt_id=99, id='trakt:episode:99')
        self.assertEqual(self.decide(), STALE)
        self.case.restart.read.assert_not_called()
        self.picker.assert_not_called()

    def test_newer_completion_blocks_both_pauses_without_showing_a_picker(self):
        self.open()
        self.start()
        done = replace(self.case.activity(), completed=True, position=None)
        pair = TraktProgress(replace(self.case.activity(), at=NOW), done)
        self.assertEqual(self.decide(as_of=LATER, read_trakt=lambda: pair), ('completed', None))
        self.picker.assert_not_called()
        self.assertFalse(self.video.landing(self.handle, 1))
        self.stop()

    def test_search_back_consumes_the_offer_without_a_landing(self):
        self.open(search=True)
        self.start()
        self.picker.return_value = -1
        self.assertEqual(self.decide(), ('cancelled', None))
        self.assertEqual(self.decide(), STALE)
        self.picker.assert_called_once()
        self.assertEqual(self.handle.sample(127, 7200)(), EventResult.ACCEPTED)
        self.assertFalse(self.video.landing(self.handle, 1))
        self.stop()

    def test_a_different_dispatched_file_cannot_resume_the_checkpoint_grant(self):
        self.open()
        self.start(SECOND)
        probe = Mock(return_value=self.case.activity())
        self.assertEqual(self.decide(as_of=LATER, read_trakt=probe), STALE)
        probe.assert_not_called()
        self.picker.assert_not_called()
        self.stop()

    def test_second_local_attempt_cannot_replay_the_saved_checkpoint(self):
        self.open()
        self.start()
        self.stop()
        self.tabs.press('select')
        self.start()
        self.assertEqual(self.decide(), STALE)
        self.case.read.assert_not_called()
        self.picker.assert_not_called()
        self.stop()

    def test_withdrawal_of_saved_list_during_picker_discards_the_choice(self):
        self.open(search=True)
        self.start()

        def withdraw(menu):
            self.case.video.preferences.save(ACCOUNT, [])
            return 0

        self.picker.side_effect = withdraw
        self.assertEqual(self.decide(), STALE)
        self.picker.assert_called_once()
        self.assertEqual(self.case.video.preferences.widget_snapshot(ACCOUNT)[1], [])
        self.assertEqual(self.handle.sample(127, 7200)(), EventResult.ACCEPTED)
        self.assertFalse(self.video.landing(self.handle, 1))
        self.stop()

    def test_captured_stop_during_picker_preserves_return_until_delivery(self):
        self.open(search=True)
        self.start()
        pending = []

        def interrupt(menu):
            pending.append(self.handle.callback('onPlayBackStopped'))
            return 0

        self.picker.side_effect = interrupt
        self.assertEqual(self.decide(), STALE)
        self.assertIsNone(self.video.take_focus(self.handle))
        stop, = pending
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertEqual(self.video.take_focus(self.handle), self.card)

    def test_incorrect_sample_cannot_attest_landing_even_after_a_correction(self):
        self.open()
        self.start()
        self.assertEqual(self.decide(), ('resume', 127))
        self.assertEqual(self.handle.sample(0, 7200)(), EventResult.ACCEPTED)
        self.assertFalse(self.video.landing(self.handle, 1))
        self.assertEqual(self.handle.sample(127, 7200)(), EventResult.ACCEPTED)
        self.assertFalse(self.video.landing(self.handle, 2))
        self.stop()

    def test_landing_rechecks_even_an_older_completion_and_cannot_retry(self):
        self.open()
        self.start()
        pause = self.case.activity()
        done = replace(pause, at=NOW, position=None, completed=True)
        pair = TraktProgress(pause, done)
        probe = Mock(return_value=pair)
        self.assertEqual(self.decide(as_of=LATER, read_trakt=probe), ('resume', 40))
        self.assertEqual(self.handle.sample(40, 7200)(), EventResult.ACCEPTED)
        probe.return_value = replace(pair, completion=replace(done, at=None))
        self.assertFalse(self.video.landing(self.handle, 1))
        probe.return_value = pair
        self.assertFalse(self.video.landing(self.handle, 2))
        self.stop()

    def test_late_shutdown_probe_can_change_evidence_before_display_acceptance_or_landing(self):
        for change in ('list', 'activity'):
            for phase in ('display', 'acceptance', 'landing'):
                with self.subTest(phase=phase, change=change):
                    self.check_withdrawal(change, phase)

    def check_withdrawal(self, change, phase):
        withdrawals = []
        armed = False
        sampled = False

        def read_list(ref):
            nonlocal armed
            stage = 'landing' if sampled else 'acceptance' if self.picker.called else 'display'
            armed = stage == phase
            return self.case.read(ref)

        def cancelled():
            if armed and not withdrawals:
                if change == 'list':
                    self.case.video.preferences.save(ACCOUNT, [])
                else:
                    probe.return_value = replace(pause, position=None, completed=True)
                withdrawals.append(phase)
            return False

        self.open(cancelled=cancelled)
        self.start()
        pause = self.case.activity()
        probe = Mock(return_value=pause)
        choice = self.decide(read_list=read_list, read_trakt=probe, as_of=LATER)
        if phase == 'landing':
            self.assertEqual(choice, ('resume', 40))
            sampled = True
            self.assertEqual(self.handle.sample(40, 7200)(), EventResult.ACCEPTED)
            self.assertFalse(self.video.landing(self.handle, 1))
        else:
            self.assertEqual(choice, STALE)
            self.assertEqual(self.picker.call_count, 1 if phase == 'acceptance' else 0)
        self.assertEqual(withdrawals, [phase])

    def test_different_trakt_edition_needs_separate_confirmation_without_private_labels(self):
        self.open()
        self.start()
        pause = replace(self.case.activity(), edition='private-cut', duration=6600)
        confirm = Mock(return_value=True)
        self.picker.return_value = 1
        self.assertEqual(self.decide(as_of=LATER, read_trakt=lambda: pause, confirm=confirm), ('resume', 40))
        menu, = self.picker.call_args.args
        confirm.assert_called_once_with(menu, 1)
        self.assertIn('Trakt · 110:00 · different edition', menu.comparison)
        for secret in (ACCOUNT, FILE, CUT, pause.edition):
            self.assertNotIn(secret, str((menu.heading, menu.rows, menu.comparison)))
        self.land(40)
        self.stop()

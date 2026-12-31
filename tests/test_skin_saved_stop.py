"""Only a measured local stop on the pending Home or Search card may update Video."""
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock

import test_skin_saved_startup as startup
from test_local_restart import ACCOUNT, CUT, FILE, NOW
from test_skin_discovery import MEDIA
from test_skin_local_progress import LATER
from test_skin_source import SECOND, local
from tools.native_playback import EventResult
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


class SavedStopTests(TestCase):
    def open(self, **options):
        flow = self.flow = startup.SavedStartupTests()
        self.addCleanup(flow.doCleanups)
        flow.open(**options)
        self.case = flow.case
        self.original = flow.before
        return flow

    def save(self, **changes):
        flow = self.flow
        args = dict(flow.options, restart=self.case.restart, at=LATER)
        del args['as_of'], args['duration']
        return flow.video.save_stop(flow.handle, **dict(args, **changes))

    def finish(self, position=40, event='onPlayBackStopped'):
        handle = self.flow.handle
        if position is not None:
            self.assertEqual(handle.sample(position, 7200)(), EventResult.ACCEPTED)
        self.assertEqual(handle.callback(event)(), EventResult.ACCEPTED)

    def unchanged(self):
        self.assertEqual(self.case.restart._path.read_bytes(), self.original)

    def test_later_home_page_requires_delivered_stop_before_return_and_reopens_a_rewind(self):
        flow = self.open(later=True)
        flow.start()
        self.assertEqual(flow.decide(), ('resume', 127))
        flow.land(127)
        self.assertEqual(flow.handle.sample(40, 7200)(), EventResult.ACCEPTED)
        stop = flow.handle.callback('onPlayBackStopped')
        self.assertFalse(self.save())
        self.unchanged()
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertTrue(self.save())
        self.assertFalse(self.save(at=LATER + timedelta(seconds=1)))
        self.assertEqual(flow.video.take_focus(flow.handle), flow.card)
        self.assertFalse(self.save(at=LATER + timedelta(seconds=1)))

        self.assertEqual(self.case.video.load().position, 40)
        self.assertEqual(self.case.video.load().at, LATER)
        for value in (ACCOUNT, FILE, CUT, 'Private movie'):
            self.assertNotIn(value.encode(), self.case.restart._path.read_bytes())
        home = SavedHome(self.case.video.path, self.case.catalogue())
        tabs = SkinTabs(home)
        for key in ('select', 'right', 'down', *(['right'] * 21)):
            card = tabs.press(key)
        panel = tabs.press('select').panel
        result = tabs.active.saved_details(panel, home, self.case.video.reopen_checkpoint(),
                                           **dict(flow.options, as_of=LATER))
        self.assertEqual(result.panel.progress, 'Resume at 0:40 · Local')
        self.assertEqual(tabs.press('back'), card)

    def test_search_uses_one_pin_choice_and_reopens_only_the_exact_aired_episode(self):
        flow = self.open(search=True, series=True)
        del flow.options['list_id']
        remote = flow.tabs.active
        prompt = Mock(return_value=0)
        details = remote.saved_details(remote.panel, self.case.home, self.case.restart,
                                       pin_prompt=prompt, **flow.options)
        self.assertEqual(details.state, 'details')
        flow.start()
        self.finish(200)
        self.assertFalse(self.save(list_id=2))
        self.unchanged()
        self.assertTrue(self.save())
        prompt.assert_called_once()
        self.assertEqual(flow.video.take_focus(flow.handle), flow.card)
        episode_id = self.case.snapshot.series[1]['trakt_id']
        saved = self.case.video.reopen_checkpoint()
        key = (*self.case.scope, self.case.origin.identity, FILE, CUT)
        self.assertIsNone(saved.read(*key, episode_id=episode_id + 1))
        self.assertEqual(saved.read(*key, episode_id=episode_id).position, 200)

        flow.tabs = SkinTabs(self.case.open_home(), cancelled=lambda: False)
        flow.video = flow.tabs.video
        for key in ('right', 'right', 'down'):
            flow.tabs.press(key)
        flow.tabs.active.edit(403, 'Series')
        flow.card = flow.tabs.active.flush()
        panel = flow.tabs.press('select').panel
        self.assertTrue(flow.tabs.active.choose_episode(panel, self.case.series, lambda _: 1))
        self.case.restart = saved
        flow.before = saved._path.read_bytes()
        flow.start()
        self.assertEqual(flow.decide(as_of=LATER, list_id=1), ('resume', 200))
        flow.land(200)
        flow.stop()

    def test_terminal_error_end_or_missing_partial_sample_cannot_replace_a_stop(self):
        for event, position in (('onPlayBackError', 40), ('onPlayBackEnded', 40),
                                ('onPlayBackStopped', None), ('onPlayBackStopped', 0),
                                ('onPlayBackStopped', 7200)):
            with self.subTest(event=event, position=position):
                flow = self.open()
                flow.start()
                self.finish(position, event)
                self.assertFalse(self.save())
                self.unchanged()
                self.assertEqual(flow.video.take_focus(flow.handle), flow.card)

    def test_another_recording_or_mismatched_grant_cannot_save_for_the_pending_file(self):
        flow = self.open()
        flow.start()
        self.finish()
        original = flow.handle
        flow.handle = self.case.video.handle
        self.assertFalse(self.save())
        flow.handle = original
        for grant in (dict(self.case.grant, fixture=SECOND), dict(self.case.grant, authorized=False)):
            self.assertFalse(self.save(grant=grant))
        self.unchanged()
        self.assertEqual(flow.video.take_focus(original), flow.card)

    def test_changed_episode_id_and_lost_saved_list_block_the_checkpoint_independently(self):
        for change in ('episode', 'list'):
            with self.subTest(change=change):
                flow = self.open(series=True, search=True)
                flow.start()
                self.finish()
                if change == 'episode':
                    self.case.snapshot.series[1].update(trakt_id=99, id='trakt:episode:99')
                else:
                    self.case.video.preferences.save(ACCOUNT, [])
                self.assertFalse(self.save())
                self.unchanged()
                self.assertEqual(flow.video.take_focus(flow.handle), flow.card)

    def test_existing_video_stop_wins_an_equal_timestamp_conflict(self):
        flow = self.open()
        flow.start()
        self.finish()
        self.assertFalse(self.save(at=NOW))
        self.unchanged()

    def test_unverified_resume_and_different_edition_cannot_replace_the_original_pause(self):
        for verified in (False, True):
            with self.subTest(verified=verified):
                flow = self.open()
                flow.start()
                self.assertEqual(flow.decide(), ('resume', 127))
                if verified:
                    flow.land(127)
                self.finish()
                self.assertFalse(self.save(edition='different-cut' if verified else CUT))
                self.unchanged()

    def test_new_widget_pause_while_reopening_list_wins_even_when_skin_clock_is_newer(self):
        flow = self.open()
        flow.start()
        self.finish()
        saved = self.case.video

        def competing_stop(ref):
            view = self.case.read(ref)
            saved.start(position=500)
            saved.stop()
            self.assertTrue(saved.save(NOW + timedelta(seconds=30)))
            return view

        self.assertFalse(self.save(read_list=competing_stop))
        self.assertEqual(saved.load().position, 500)
        self.assertEqual(flow.video.take_focus(flow.handle), flow.card)

    def test_supplied_media_stop_cannot_replace_a_local_pause_for_the_same_title(self):
        flow = self.open()
        status, flow.handle = flow.video.request(flow.tabs.active.panel, requested=True, scope='supplied',
                                                 supplied=lambda title: [local(title, MEDIA)], prompt=lambda _: 0)
        self.assertEqual(status, 'accepted')
        self.assertEqual(flow.handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.finish()
        self.assertFalse(self.save())
        self.case.read.assert_not_called()
        self.unchanged()
        self.assertEqual(flow.video.take_focus(flow.handle), flow.card)

    def test_shutdown_during_membership_read_preserves_the_existing_pause(self):
        cancelled = Mock(return_value=False)
        flow = self.open(cancelled=cancelled)
        flow.start()
        self.finish()

        def read_list(ref):
            result = self.case.read(ref)
            cancelled.return_value = True
            return result

        self.assertFalse(self.save(read_list=read_list))
        self.case.read.assert_called_once_with(self.case.video.ref)
        self.unchanged()

    def test_first_shutdown_probe_cannot_overwrite_a_widget_update(self):
        cancelled = Mock(return_value=False)
        flow = self.open(cancelled=cancelled)
        flow.start()
        self.finish()
        saved = self.case.video
        saved.start(position=500)
        saved.stop()

        def competing_stop():
            cancelled.side_effect = None
            self.assertTrue(saved.save(NOW + timedelta(seconds=30)))
            return False

        cancelled.side_effect = competing_stop
        self.assertFalse(self.save())
        self.assertEqual(saved.load().position, 500)
        self.assertEqual(flow.video.take_focus(flow.handle), flow.card)

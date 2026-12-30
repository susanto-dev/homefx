"""An unchanged attempt tag cannot excuse a change of recorded file."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import SECOND, source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class FileControlTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.player.getPlayingFile = Mock(return_value=SECOND)
        self.player.getAvailableSubtitleStreams = Mock(return_value=['eng'])
        self.player.setSubtitleStream = Mock(return_value=None)
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: 4,
                                        playing_file=self.player.getPlayingFile)
        self.start()

    def start(self):
        self.assertEqual(self.session.choose(MOVIE, [source(), source(SECOND)], lambda _: 1),
                         PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

    def replay(self):
        self.assertEqual(self.session.callbacks.sample(18, 90)(), EventResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        previous = self.session.current
        self.start()
        return previous

    def test_same_file_replay_can_seek_then_select_a_track(self):
        previous = self.replay()
        seeks = []
        self.assertTrue(self.session.controls.resume(previous, lambda _: True, seeks.append))
        self.assertEqual(seeks, [18])
        self.assertEqual(self.session.controls.select_subtitle(lambda _: 0, requested=True), 'selected')
        self.player.setSubtitleStream.assert_called_once_with(0)
        self.assertEqual(self.player.items, [SECOND, SECOND])

    def test_switch_to_another_authorized_candidate_in_picker_blocks_setter(self):
        def pick(_):
            self.player.getPlayingFile.return_value = FIXTURE
            return 0

        self.assertEqual(self.session.controls.select_subtitle(pick, requested=True), 'stale')
        self.player.setSubtitleStream.assert_not_called()

    def test_switch_before_search_blocks_dialog_even_if_path_returns(self):
        dialog = Mock(return_value='selected')
        for path in (FIXTURE, SECOND):
            self.player.getPlayingFile.return_value = path
            self.assertEqual(self.session.controls.search_subtitles(dialog, requested=True), 'stale')
        dialog.assert_not_called()

    def test_owner_probe_cannot_redirect_search_picker_or_setter_to_another_file(self):
        for stage, reads in (('search', 0), ('picker', 2), ('setter', 4)):
            with self.subTest(stage=stage):
                self.player.getAvailableSubtitleStreams.reset_mock()
                path, checked, armed = SECOND, False, False

                def playing_file(target=reads):
                    nonlocal checked
                    checked = armed and self.player.getAvailableSubtitleStreams.call_count == target
                    return path

                def owner():
                    nonlocal path
                    if checked:
                        path = FIXTURE
                    return 4

                self.session = RecordingSession(self.player, 4, lambda: False, owner, playing_file=playing_file)
                self.start()
                armed = True
                dialog = Mock(return_value=0)
                controls = self.session.controls
                control = controls.search_subtitles if stage == 'search' else controls.select_subtitle
                self.assertEqual(control(dialog, requested=True), 'stale')
                self.assertEqual(path, FIXTURE)
                self.assertEqual(dialog.call_count, int(stage == 'setter'))
                self.player.setSubtitleStream.assert_not_called()

    def test_final_owner_probe_cannot_transfer_search_or_track_to_same_file_replacement(self):
        for stage, reads in (('search', 0), ('picker', 2), ('setter', 4)):
            with self.subTest(stage=stage):
                self.player.getAvailableSubtitleStreams.reset_mock()
                replacement = Mock(return_value=SECOND)
                checks = 0
                armed = False

                def playing_file(target=reads):
                    nonlocal checks
                    if armed and self.player.getAvailableSubtitleStreams.call_count == target:
                        checks += 1
                    return SECOND

                def owner():
                    if checks == 2:
                        self.session._playing_file = replacement
                    return 4

                self.session = RecordingSession(self.player, 4, lambda: False, owner, playing_file=playing_file)
                self.start()
                callbacks = self.session.callbacks
                self.assertEqual(callbacks.sample(10, 90)(), EventResult.ACCEPTED)
                armed = True
                dialog = Mock(return_value=0)
                controls = self.session.controls
                control = controls.search_subtitles if stage == 'search' else controls.select_subtitle
                self.assertEqual(control(dialog, requested=True), 'stale')
                self.assertIs(self.session._playing_file, replacement)
                self.assertEqual(dialog.call_count, int(stage == 'setter'))
                self.player.setSubtitleStream.assert_not_called()
                replacement.assert_not_called()

                # Restoring the reader cannot restore evidence from this attempt.
                armed = False
                checks = 0
                self.session._playing_file = playing_file
                self.assertEqual(callbacks.sample(20, 90)(), EventResult.STALE)
                self.assertEqual(callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
                self.assertIsNone(self.session.current.stopped_bookmark())

    def test_pending_file_change_during_final_owner_check_blocks_control(self):
        for stage, reads in (('search', 0), ('setter', 4), ('resume', 0)):
            with self.subTest(stage=stage):
                self.player.getAvailableSubtitleStreams.reset_mock()
                checking, release = Event(), Event()
                pending = []
                probes = 0
                armed = False
                # Duplicate AV start does not by itself close the resume
                # window. Its file check overlaps the final ownership probe.
                event = 'onAVStarted' if stage == 'resume' else 'onPlayBackPaused'

                def playing_file(target=reads):
                    nonlocal probes
                    if armed and self.player.getAvailableSubtitleStreams.call_count == target:
                        probes += 1
                        if probes == 3:
                            checking.set()
                            release.wait(5)
                            return FIXTURE
                    return SECOND

                def owner():
                    if probes == 2 and not pending:
                        pending.append(worker.submit(self.session.callbacks.callback(event)))
                        checking.wait(5)
                    return 4

                self.session = RecordingSession(self.player, 4, lambda: False, owner, playing_file=playing_file)
                self.start()
                previous = self.replay() if stage == 'resume' else None
                armed = True
                controls = self.session.controls
                dialog = Mock(return_value=True if stage == 'resume' else 0)
                seek = Mock(return_value=None)
                with ThreadPoolExecutor(max_workers=1) as worker:
                    try:
                        if stage == 'resume':
                            result = controls.resume(previous, dialog, seek)
                        else:
                            action = controls.search_subtitles if stage == 'search' else controls.select_subtitle
                            result = action(dialog, requested=True)
                        self.assertTrue(checking.is_set())
                        self.assertFalse(pending[0].done())
                    finally:
                        release.set()
                    self.assertEqual(pending[0].result(), EventResult.STALE)
                self.assertEqual(dialog.call_count, int(stage == 'setter'))
                self.player.setSubtitleStream.assert_not_called()
                seek.assert_not_called()
                self.assertEqual(result, False if stage == 'resume' else 'stale')

    def test_shutdown_during_file_confirmation_blocks_search(self):
        stopped = False

        def check_file():
            nonlocal stopped
            stopped = self.player.getPlayingFile.call_count == 2
            return SECOND

        self.session = RecordingSession(self.player, 4, lambda: stopped, lambda: 4,
                                        playing_file=self.player.getPlayingFile)
        self.start()
        self.player.getPlayingFile.reset_mock()
        self.player.getPlayingFile.side_effect = check_file
        dialog = Mock(return_value='selected')
        self.assertEqual(self.session.controls.search_subtitles(dialog, requested=True), 'stale')
        self.assertTrue(stopped)
        dialog.assert_not_called()

    def test_owner_check_after_resume_approval_cannot_seek_another_file(self):
        for stage in ('before source recheck', 'after source recheck'):
            with self.subTest(stage=stage):
                approved = rechecked = checked = False
                path = SECOND

                def approve(_):
                    nonlocal approved
                    approved = True
                    return True

                def playing_file(when=stage):
                    nonlocal checked
                    checked = approved and (when == 'before source recheck' or rechecked)
                    return path

                def owner():
                    nonlocal path
                    if checked:
                        path = FIXTURE
                    return 4

                self.session = RecordingSession(self.player, 4, lambda: False, owner, playing_file=playing_file)
                self.start()
                previous = self.replay()
                bookmark = previous.stopped_bookmark

                def read_source(read=bookmark):
                    nonlocal rechecked
                    result = read()
                    rechecked = approved
                    return result

                previous.stopped_bookmark = read_source
                seek = Mock(return_value=None)
                self.assertFalse(self.session.controls.resume(previous, approve, seek))
                self.assertEqual(path, FIXTURE)
                seek.assert_not_called()

    def test_switch_during_resume_confirmation_blocks_seek(self):
        previous = self.replay()
        seeks, prompts = [], []

        def confirm(position):
            prompts.append(position)
            self.player.getPlayingFile.return_value = FIXTURE
            return True

        self.assertFalse(self.session.controls.resume(previous, confirm, seeks.append))
        self.assertEqual(prompts, [18])
        self.assertEqual(seeks, [])

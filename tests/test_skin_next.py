"""Home Next keeps the completed and offered episodes bound through recording."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import Mock

from test_native_next import NEXT
from test_native_playback import EPISODE
from test_native_series import row
from test_skin_source import SECOND, local

from tools.resume_choice import Activity
from tools.skin_details import open_details
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_home import HomeRows
from tools.skin_next import choose_next
from tools.skin_panel import DetailsPanel
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot
from tools.skin_search_details import request_sources, search_panel
from tools.skin_search_session import SearchSession
from tools.skin_source import SkinSource
from tools.skin_unified_search import local_search
from tools.skin_view import home_window


class HomeNextTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        show = EPISODE['show_trakt_id']
        items = Title('show', 8, 'Other'), Title('movie', show, 'Film'), Title('show', show, 'Series')
        listing = Playlist(5, 'Private', 'viewer', True, items)
        self.catalogue = PlaylistCatalogue(*self.scope, [listing], lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(5)
        self.window = home_window(self.rows, 203)
        self.card = open_details(self.rows, self.window, 5, 'show', show)
        self.source = SkinSource(self.rows, lambda: False)
        now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        activity = Activity(*self.scope, EPISODE, 'cut', 600, now, None, True, completed=True)
        self.series = [row(EPISODE, True, 31), row(NEXT, False, 32)]
        self.snapshot = ProgressSnapshot(*self.scope, EPISODE.copy(), 'cut', 600, now,
                                         local=activity, successor=NEXT.copy(), series=self.series)
        self.read = Mock(return_value=self.snapshot)
        self.confirm = Mock(return_value=True)
        self.pick = Mock(return_value=1)

    def choose(self):
        return choose_next(self.rows, self.card, self.read, self.confirm)

    def record(self, choice, requested=True):
        return self.source.choose(self.card, choice, requested=requested,
                                  local=[local(NEXT), local(NEXT, SECOND)], picker=self.pick)

    def search(self):
        self.session = SearchSession(local_search(self.rows, 103, 'Series'))
        show = EPISODE['show_trakt_id']
        page = self.session.search_trakt(self.rows, (Title('show', show, 'Series'),))
        self.card = page.select(self.rows, 'show', show)
        return page

    def test_search_next_needs_confirmation_then_an_explicit_video_choice(self):
        page = self.search()
        self.confirm.return_value = False
        self.assertIsNone(self.choose())
        self.assertEqual(self.confirm.call_args.args[0].progress, 'Next · S3E1')
        self.confirm.return_value = True
        choice = self.choose()
        self.assertEqual(self.source.recorded, ())
        panel = search_panel(self.rows, self.card, episode=choice)
        self.assertEqual(panel.episode, 'S3E1')
        self.assertIn('Choose personal source', panel.actions)
        reader = Mock(return_value=[local(NEXT)])
        status = request_sources(self.source, self.card, requested=True, episode=choice,
                                 local=reader, supplied=None, cloud=None, scope='local', picker=lambda *_: 0)
        self.assertEqual(status, 'accepted')
        reader.assert_called_with(NEXT)
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.source.take_focus(handle), (page, 0))
        self.assertIsNone(self.source.take_focus(handle))

    def test_search_back_during_confirmation_retires_next(self):
        self.search()
        self.confirm.side_effect = lambda _: bool(self.session.back(self.rows))
        self.assertIsNone(self.choose())
        self.read.assert_called_once_with()

    def test_search_filter_change_during_source_choice_cancels_recording(self):
        self.search()
        choice = self.choose()
        self.assertIsNotNone(choice)
        self.pick.side_effect = lambda *_: 0 if self.session.change_filter(self.rows, 402) else 1
        self.assertNotEqual(self.record(choice), 'accepted')
        self.pick.assert_called_once()
        self.assertEqual(self.source.recorded, ())

    def test_separate_confirmations_and_one_filtered_return(self):
        choice = self.choose()
        self.confirm.assert_called_once_with(DetailsPanel('next', 'Series', 'Next · S3E1'))
        self.assertEqual(self.read.call_count, 2)
        self.assertEqual(choice.identity(self.rows, self.card), NEXT)
        self.assertEqual(self.record(choice, requested=False), 'ignored')
        self.pick.assert_not_called()
        self.assertEqual(self.source.recorded, ())
        self.read.return_value = replace(self.snapshot, series=self.series[::-1])
        self.assertEqual(self.record(choice), 'accepted')
        self.assertEqual(self.source.recorded, (SECOND,))
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        stop = handle.callback('onPlayBackStopped')
        self.assertIsNone(self.source.take_focus(handle))
        stop()
        self.assertEqual(self.source.take_focus(handle), (self.window, 0, 1))
        self.assertIsNone(self.source.take_focus(handle))

    def test_back_does_not_reread_or_open_another_dialog(self):
        for answer in (False, None, 1, RuntimeError('private')):
            self.confirm.side_effect = [answer]
            self.read.reset_mock()
            self.assertIsNone(self.choose())
            self.read.assert_called_once_with()
        self.confirm.side_effect = lambda _: self.choose()
        self.confirm.reset_mock()
        self.assertIsNone(self.choose())
        self.assertEqual(self.confirm.call_count, 1)
        self.assertEqual(self.source.recorded, ())

    def test_manual_episode_picker_and_next_confirmation_cannot_overlap(self):
        series = Mock(return_value=SeriesSnapshot(*self.scope, self.snapshot.as_of, self.series))
        manual = Mock(return_value=0)
        self.confirm.side_effect = lambda _: choose_episode(self.rows, self.card, series, manual)
        self.assertIsNone(self.choose())
        series.assert_not_called()
        manual.assert_not_called()
        self.read.reset_mock()
        replay = choose_episode(self.rows, self.card, series, lambda _: 0 if self.choose() is None else 1)
        self.read.assert_not_called()
        self.assertEqual(replay.identity(self.rows, self.card), EPISODE)

    def test_no_prompt_for_resume_foreign_progress_or_missing_relationship(self):
        pause = replace(self.snapshot.local, position=30, completed=False)
        for change in (dict(local=pause), dict(local=None), dict(account='other'),
                       dict(successor=None), dict(series=[self.series[1]])):
            self.read.return_value = replace(self.snapshot, **change)
            self.assertIsNone(self.choose())
        self.confirm.assert_not_called()

    def test_lost_card_after_confirmation_never_reads_progress_again(self):
        def revoke(_):
            self.catalogue.revoke(5)
            return True

        self.confirm.side_effect = revoke
        self.assertIsNone(self.choose())
        self.read.assert_called_once_with()

    def test_same_label_cannot_hide_replacement_or_older_snapshot(self):
        for changed in ([dict(self.series[0], trakt_id=41), self.series[1]],
                        [self.series[0], dict(self.series[1], trakt_id=42)]):
            self.read.side_effect = [self.snapshot, replace(self.snapshot, series=changed)]
            self.assertIsNone(self.choose())
        earlier = replace(self.snapshot, as_of=self.snapshot.as_of - timedelta(seconds=1))
        self.read.side_effect = [self.snapshot, earlier]
        self.assertIsNone(self.choose())

    def test_newer_resume_withdraws_choice_even_if_completion_later_reappears(self):
        choice = self.choose()
        later = self.snapshot.as_of + timedelta(minutes=1)
        pause = replace(self.snapshot.local, at=later, position=30, completed=False)
        self.read.return_value = replace(self.snapshot, as_of=later, trakt=pause)
        self.assertNotEqual(self.record(choice), 'accepted')
        self.read.return_value = self.snapshot
        self.assertIsNone(choice.identity(self.rows, self.card))
        self.pick.assert_not_called()
        self.assertEqual(self.source.recorded, ())

    def test_earlier_gap_opened_in_source_picker_prevents_recording(self):
        def correct(*_):
            self.series.append(row(dict(EPISODE, episode=4), False, 33))
            return 0

        self.pick.side_effect = correct
        self.assertNotEqual(self.record(self.choose()), 'accepted')
        self.pick.assert_called_once()
        self.assertEqual(self.source.recorded, ())

    def test_last_recorder_poll_can_withdraw_completion_without_replay(self):
        choice = self.choose()
        self.read.reset_mock()

        def poll():
            if self.read.call_count == 4:
                self.series[0].update(watched=False, aired_unwatched=True)
            return False

        self.source = SkinSource(self.rows, poll)
        self.assertEqual(self.record(choice), 'start_uncertain')
        self.assertEqual(self.source.recorded, ())
        self.series[0].update(watched=True, aired_unwatched=False)
        self.assertEqual(self.record(self.choose()), 'busy')
        self.assertEqual(self.source.recorded, ())

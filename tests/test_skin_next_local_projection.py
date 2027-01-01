"""Choose a named successor from the final page of a large local Search."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_episode_local_projection as fixture
from test_native_series import row
from test_skin_resume import NOW
from test_skin_source import EPISODE, local
from tools.resume_choice import Activity
from tools.skin_next import choose_next
from tools.skin_progress import ProgressSnapshot
from tools.skin_search_details import request_sources
from tools.skin_source import SkinSource


class LocalNextProjectionTests(TestCase):
    def setUp(self):
        self.case = fixture.LocalEpisodeProjectionTests()
        self.case.setUp()
        previous = dict(EPISODE, show_trakt_id=10000)
        self.next = dict(previous, season=3, episode=1)
        activity = Activity('viewer', 4, previous, 'cut', 600, NOW, None, True, completed=True)
        series = [row(previous, True, 31), dict(row(self.next, False, 32), title='Orbit [Part 1]')]
        self.view = ProgressSnapshot('viewer', 4, previous, 'cut', 600, NOW,
                                     local=activity, successor=self.next, series=series)
        self.progress = Mock(return_value=self.view)
        self.confirm = Mock(return_value=True)
        self.source = SkinSource(self.case.rows, lambda: False)
        self.reader = Mock(side_effect=lambda title: [local(title)])

    def choose(self):
        return choose_next(self.case.rows, self.case.show, self.progress, self.confirm, show_titles=True)

    def request(self, choice):
        return request_sources(self.source, self.case.show, episode=choice, requested=True, local=self.reader,
                               supplied=None, cloud=None, scope='local', picker=lambda *_: 0)

    def test_next_confirms_once_then_rechecks_progress_until_recording_and_returns_to_page_500(self):
        catalogue = self.case.catalogue
        with patch.object(catalogue, '_title_matches', wraps=catalogue._title_matches) as scan:
            choice = self.choose()
            self.confirm.assert_called_once()
            panel = self.confirm.call_args.args[0]
            self.assertEqual((panel.title, panel.progress, panel.episode_title),
                             ('Show 10000', 'Next · S3E1', 'Orbit (Part 1)'))
            self.reader.assert_not_called()
            self.assertEqual(self.request(choice), 'accepted')
            self.reader.assert_called_once_with(self.next)
            handle = self.source.local_callbacks
            handle.callback('onAVStarted')()
            handle.callback('onPlayBackStopped')()
            self.assertEqual(self.source.take_focus(handle), (self.case.page, 19))
            self.assertEqual((scan.call_count, self.case.probe.call_count, self.progress.call_count), (4, 122, 7))

    def test_withdrawal_during_confirmation_prevents_the_second_progress_read(self):
        def withdraw(_):
            self.case.catalogue.revoke(1)
            return True

        self.confirm.side_effect = withdraw
        self.assertIsNone(self.choose())
        self.progress.assert_called_once_with()

    def test_withdrawal_in_progress_reader_cannot_disclose_successor_to_local_reader(self):
        choice = self.choose()
        self.assertIsNotNone(choice)

        def withdraw():
            self.case.catalogue.revoke(1)
            return self.view

        self.progress.side_effect = withdraw
        self.assertNotEqual(self.request(choice), 'accepted')
        self.reader.assert_not_called()
        self.assertEqual(self.source.recorded, ())

    def test_invalid_initial_label_cannot_use_a_standalone_card_for_progress(self):
        self.case.show = replace(self.case.show, _label='Another')
        self.assertIsNone(self.choose())
        self.progress.assert_not_called()
        self.confirm.assert_not_called()

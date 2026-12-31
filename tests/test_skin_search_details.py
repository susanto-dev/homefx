"""Search through detail selection, Video's personal picker and recording-only return."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock, patch

from test_native_series import row
from test_skin_resume import NOW, REMOTE
from test_skin_source import EPISODE, FILE, MOVIE, local
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot, progress_for
from tools.skin_resume import resume_local
from tools.skin_search_details import SearchPanel, request_sources, search_panel
from tools.skin_source import SkinSource
from tools.skin_unified_search import local_search


class SearchDetailsTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        self.titles = (Title('movie', 8, 'Private [B]Moon'), Title('show', 8, 'Moon series'))
        listing = Playlist(3, 'Weekend', 'viewer', True, self.titles)
        self.catalogue = PlaylistCatalogue(*self.scope, [listing], lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.results = local_search(self.rows, 401, 'Moon')
        self.movie = self.results.select(self.rows, 'movie', 8)
        self.show = self.results.select(self.rows, 'show', 8)
        self.progress = ProgressSnapshot(*self.scope, MOVIE, 'cut', 7200, NOW, trakt=REMOTE)
        aired = row(EPISODE, True, 31)
        future = dict(row(dict(EPISODE, episode=4), False, 32), release_status='upcoming',
                      release_at=NOW + timedelta(days=1), aired_unwatched=False)
        self.series = SeriesSnapshot(*self.scope, NOW, [future, aired])
        self.source = SkinSource(self.rows, lambda: False)
        self.reader = Mock(side_effect=lambda identity: [local(identity)])
        self.picker = Mock(return_value=0)

    def request(self, selection, **changes):
        args = dict(requested=True, local=self.reader, supplied=None, cloud=None, scope='local', picker=self.picker)
        return request_sources(self.source, selection, **dict(args, **changes))

    def test_opening_a_movie_or_series_never_requests_a_source(self):
        panel = search_panel(self.rows, self.movie, self.progress)
        self.assertEqual(panel, SearchPanel('resume', 'movie', 8, 'Private (B)Moon', '',
                                           'Resume at 40:00 · Trakt', ('Choose personal source',)))
        self.assertNotIn('Private', repr(panel))
        self.assertEqual(search_panel(self.rows, self.show),
                         SearchPanel('empty', 'show', 8, 'Moon series', actions=('Choose episode',)))
        self.assertEqual(self.request(self.movie, requested=1), 'ignored')
        self.assertEqual(self.request(self.show), 'invalid')
        self.assertEqual(self.request(self.show, episode=EPISODE), 'invalid')
        self.reader.assert_not_called()
        self.picker.assert_not_called()
        self.assertEqual(self.source.recorded, ())

    def test_movie_requires_an_explicit_source_and_separate_resume_decision(self):
        self.assertEqual(self.request(self.movie, picker=lambda *_: -1), 'cancelled')
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.request(self.movie), 'accepted')
        self.reader.assert_called_with(MOVIE)
        self.assertEqual(self.source.recorded, (FILE,))
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        prompt = Mock(return_value='beginning')
        decision = resume_local(self.source, handle, started_ns=0, as_of=NOW,
                                read=lambda: self.progress, prompt=prompt)
        self.assertEqual(prompt.call_args.args[0].options, (('trakt', 2400),))
        self.assertEqual(decision, ('beginning', None))
        self.assertIsNone(self.source.take_focus(handle))
        handle.callback('onPlayBackStopped')()
        page, index = self.source.take_focus(handle)
        self.assertEqual((page.cards, index), (self.results.cards, 0))
        self.assertIsNone(self.source.take_focus(handle))

    def test_trakt_result_outside_playlists_uses_personal_groups_in_order(self):
        page = self.results.search_trakt(self.rows, (Title('movie', 17, 'Moon crossing'),))
        selection = page.select(self.rows, 'movie', 17)
        self.assertEqual(search_panel(self.rows, selection).title, 'Moon crossing')
        reads = []

        def reader(group):
            def read(identity):
                reads.append((group, identity))
                return [local(identity)] if group == 'local' else []
            return read

        status = self.request(selection, scope=None, local=reader('local'),
                              supplied=reader('supplied'), cloud=reader('cloud'))
        self.assertEqual(status, 'accepted')
        self.assertEqual(reads, [(name, dict(kind='movie', trakt_id=17)) for name in ('local', 'supplied', 'cloud')])
        self.picker.assert_called_once_with((('local', 'local', 0),), (), False)
        self.assertEqual(self.source.recorded, (FILE,))

    def test_only_a_selected_aired_episode_can_open_sources(self):
        picker = Mock(return_value=0)
        episode = choose_episode(self.rows, self.show, lambda: self.series, picker)
        picker.assert_called_once_with(('S2E3 · Watched',))
        self.reader.assert_not_called()
        progress = replace(self.progress, identity=EPISODE, trakt=replace(REMOTE, identity=EPISODE))
        panel = search_panel(self.rows, self.show, progress, episode=episode)
        self.assertEqual((panel.episode, panel.progress), ('S2E3', 'S2E3 · Resume at 40:00 · Trakt'))
        self.assertIn('Choose personal source', panel.actions)
        self.assertEqual(self.request(self.show, episode=episode), 'accepted')
        self.reader.assert_called_once_with(EPISODE)
        self.assertEqual(self.source.recorded, (FILE,))

    def test_trakt_show_progress_cannot_choose_an_episode_and_stop_restores_search(self):
        page = self.results.search_trakt(self.rows, self.titles)
        show = page.select(self.rows, 'show', 8)
        progress = replace(self.progress, identity=EPISODE, trakt=replace(REMOTE, identity=EPISODE))
        panel = search_panel(self.rows, show, progress)
        self.assertEqual((panel.state, panel.actions), ('resume', ('Choose episode',)))
        self.assertIsNone(choose_episode(self.rows, show, lambda: self.series, lambda _: -1))
        self.assertEqual(self.request(show), 'invalid')
        self.reader.assert_not_called()
        episode = choose_episode(self.rows, show, lambda: self.series, lambda _: 0)
        self.assertEqual(self.request(show, episode=episode), 'accepted')
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        restored, index = self.source.take_focus(handle)
        self.assertEqual((restored.source, restored.cards, index), ('trakt', page.cards, 1))

    def test_generation_change_while_choosing_an_episode_invalidates_both_views(self):
        def switch(_):
            self.scope = ('viewer', 5)
            return 0

        self.assertIsNone(choose_episode(self.rows, self.show, lambda: self.series, switch))
        self.assertEqual(search_panel(self.rows, self.show), SearchPanel('unavailable'))
        self.assertNotEqual(self.request(self.movie), 'accepted')
        self.reader.assert_not_called()

    def test_lost_local_result_during_recording_cannot_prompt_or_restore_focus(self):
        self.assertEqual(self.request(self.movie), 'accepted')
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        self.catalogue.revoke(3)
        prompt = Mock()
        decision = resume_local(self.source, handle, started_ns=0, as_of=NOW,
                                read=lambda: self.progress, prompt=prompt)
        self.assertEqual(decision, ('stale', None))
        prompt.assert_not_called()
        handle.callback('onPlayBackStopped')()
        self.assertIsNone(self.source.take_focus(handle))

    def test_same_number_from_a_different_result_or_episode_cannot_substitute(self):
        episode = choose_episode(self.rows, self.show, lambda: self.series, lambda _: 0)
        other = self.results.search_trakt(self.rows, self.titles).select(self.rows, 'show', 8)
        self.assertEqual(self.request(other, episode=episode), 'invalid')
        self.assertEqual(self.request(self.movie, episode=episode), 'invalid')
        wrong = dict(EPISODE, episode=4)
        progress = replace(self.progress, identity=wrong, trakt=replace(REMOTE, identity=wrong))
        self.assertEqual(search_panel(self.rows, self.show, progress, episode=episode), SearchPanel('unavailable'))
        self.reader.assert_not_called()

    def test_episode_correction_or_withdrawn_search_during_picker_cannot_dispatch(self):
        episode = choose_episode(self.rows, self.show, lambda: self.series, lambda _: 0)

        def correct(*_):
            self.series.series[1]['trakt_id'] = 40
            return 0

        def withdraw(*_):
            self.catalogue.revoke(3)
            return 0

        self.assertNotEqual(self.request(self.show, episode=episode, picker=correct), 'accepted')
        self.assertNotEqual(self.request(self.movie, picker=withdraw), 'accepted')
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(search_panel(self.rows, self.movie), SearchPanel('unavailable'))

    def test_revocation_during_progress_discards_the_private_panel(self):
        def revoke(*args):
            view = progress_for(*args)
            self.catalogue.revoke(3)
            return view

        with patch('tools.skin_search_details.progress_for', side_effect=revoke):
            self.assertEqual(search_panel(self.rows, self.movie, self.progress), SearchPanel('unavailable'))

    def test_changed_account_retires_results_and_no_progress_crosses_profiles(self):
        wrong = replace(self.progress, generation=5)
        self.assertEqual(search_panel(self.rows, self.movie, wrong), SearchPanel('unavailable'))
        self.scope = ('other', 4)
        self.assertEqual(search_panel(self.rows, self.movie, self.progress), SearchPanel('unavailable'))
        self.assertNotEqual(self.request(self.movie), 'accepted')
        self.reader.assert_not_called()

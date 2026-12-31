"""Read a reopened Video stop from current typed Search details, without dispatch."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import test_local_restart as video
import test_skin_local_episode as shows
import test_skin_local_progress as movies
from tools.restart_progress import TraktProgress
from tools.resume_choice import Activity
from tools.skin_episodes import choose_episode
from tools.skin_local_progress import saved_search_panel
from tools.skin_playlists import ListingInfo, Title
from tools.skin_restart import SavedHome
from tools.skin_search_details import SearchPanel
from tools.skin_typing import TypingSearch
from tools.skin_tabs import SkinTabs


DENIED = SearchPanel('unavailable')


class SavedSearchTests(TestCase):
    def open(self, *, series=False):
        case = self.case = shows.SavedEpisodeProgressTests() if series else movies.SavedMovieProgressTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.rows = case.home.rows
        self.tab = TypingSearch(self.rows)
        self.tab.edit(403 if series else 402, 'Series' if series else 'movie')
        self.page = self.tab.flush()
        self.details = self.page.select(self.rows, 'show', 20) if series else self.page.select(self.rows, 'movie', 10)

    def panel(self, **changes):
        case = self.case
        options = dict(list_id=1, home_scope=lambda: case.scope, snapshot=case.video.preferences.widget_snapshot,
                       read_list=case.read, grant=case.grant, edition=video.CUT, duration=7200, as_of=video.NOW)
        return saved_search_panel(case.home, self.details, case.restart, **dict(options, **changes))

    def test_reopened_movie_keeps_query_filter_focus_and_checkpoint(self):
        self.open()
        before = self.case.restart._path.read_bytes()
        self.assertEqual(self.panel(), SearchPanel('resume', 'movie', 10, 'Private movie',
                                                  '', 'Resume at 2:07 · Local', ('Choose personal source',)))
        self.case.read.assert_called_once_with(self.case.video.ref)
        self.assertEqual(self.details.return_focus(self.rows), (self.page, 0))
        self.assertEqual(self.case.restart._path.read_bytes(), before)
        self.assertEqual(self.panel(as_of=movies.LATER, read_trakt=self.case.activity).progress,
                         'Resume at 0:40 · Trakt')

    def test_search_page_one_can_match_a_later_mixed_page_with_an_alias(self):
        self.open()
        case = self.case
        prefix = tuple(Title('show', i, 'Other') for i in range(100, 120))
        case.pin = replace(case.pin, items=prefix + case.pin.items)
        case.video.items[:0] = [dict(type='show', show=dict(ids=dict(trakt=t.id), title=t.title)) for t in prefix]
        case.home = SavedHome(case.video.path, case.catalogue())
        self.rows = case.home.rows
        self.tab = TypingSearch(self.rows)
        self.tab.edit(402, 'Alias')
        self.assertEqual(self.tab.flush().cards, ())
        page = self.tab.search_trakt((Title('movie', 10, 'Alias', ListingInfo('Public overview')),))
        self.details = page.select(self.rows, 'movie', 10)
        view = self.panel()
        self.assertEqual((view.title, view.description, view.progress),
                         ('Alias', 'Public overview', 'Resume at 2:07 · Local'))
        self.assertEqual(self.details.return_focus(self.rows), (page, 0))
        self.tab.back()
        self.assertEqual(self.panel(), DENIED)
        case.read.assert_called_once_with(case.video.ref)

    def test_public_metadata_cannot_replace_membership_even_with_grant_and_stop(self):
        self.open()
        case = self.case
        case.pin = replace(case.pin, items=(Title('show', 10, 'Private movie'),))
        case.home.refresh(case.catalogue())
        self.tab = TypingSearch(self.rows)
        self.tab.edit(402, 'movie')
        self.assertEqual(self.tab.flush().cards, ())
        self.details = self.tab.search_trakt((Title('movie', 10, 'Private movie'),)).select(self.rows, 'movie', 10)
        self.assertEqual(self.panel(), DENIED)
        case.read.assert_not_called()

    def test_wrong_list_hidden_pin_or_changed_video_page_cannot_read_stop(self):
        self.open()
        case = self.case
        case.restart.read = Mock(wraps=case.restart.read)
        for key in (True, 2, None):
            self.assertEqual(self.panel(list_id=key), DENIED)
        case.read.assert_not_called()
        case.video.items.reverse()
        self.assertEqual(self.panel(), DENIED)
        case.video.items.reverse()
        other = SavedHome(case.video.path, case.catalogue())
        other.rows.hide(1)
        other.save()
        self.assertEqual(self.panel(), DENIED)
        case.read.assert_called_once_with(case.video.ref)
        case.restart.read.assert_not_called()

    def test_selecting_the_same_title_again_retires_previous_details(self):
        self.open()
        previous = self.details
        self.details = self.page.select(self.rows, 'movie', 10)
        self.assertEqual(self.panel().state, 'resume')
        self.details = previous
        self.assertEqual(self.panel(), DENIED)
        self.case.read.assert_called_once_with(self.case.video.ref)

    def test_missing_local_checkpoint_cannot_be_replaced_by_an_activity_probe(self):
        self.open()
        activity = Mock(side_effect=self.case.activity)
        self.assertEqual(self.panel(edition='different', as_of=movies.LATER, read_trakt=activity), DENIED)
        activity.assert_not_called()

    def test_retyping_during_final_guard_suppresses_the_entire_panel(self):
        self.open()
        case = self.case
        case.restart.read = Mock(wraps=case.restart.read)
        result = case.video.view

        def guard():
            result['guard']()
            if case.restart.read.called:
                self.tab.edit(402, 'new text')

        self.assertEqual(self.panel(read_list=lambda _: dict(result, guard=guard)), DENIED)
        case.restart.read.assert_called_once()
        self.assertEqual(self.tab.flush().query, 'new text')

    def test_only_a_current_choice_from_this_search_can_display_the_saved_episode(self):
        self.open(series=True)
        case = self.case
        self.assertEqual(self.panel(), DENIED)
        self.assertEqual(self.panel(episode=case.episode), DENIED)
        case.read.assert_not_called()
        chosen = choose_episode(self.rows, self.details, case.series, lambda _: 1)
        view = self.panel(episode=chosen)
        self.assertEqual((view.episode, view.progress), ('S1E2', 'S1E2 · Resume at 2:07 · Local'))
        self.assertEqual(self.details.return_focus(self.rows), (self.page, 0))
        case.snapshot.series[1].update(trakt_id=99, id='trakt:episode:99')
        self.assertEqual(self.panel(episode=chosen), DENIED)
        replacement = choose_episode(self.rows, self.details, case.series, lambda _: 1)
        self.assertIsNotNone(replacement)
        self.assertEqual(self.panel(episode=replacement), DENIED)
        self.assertEqual(case.restart.read.call_count, 2)

    def test_tab_remote_replaces_only_current_details_with_verified_progress(self):
        self.open()
        case = self.case
        tabs = SkinTabs(case.home)
        for key in ('right', 'right', 'down'):
            tabs.press(key)
        remote = tabs.active
        remote.edit(402, '$INFO[x]')
        self.assertEqual(remote.flush().query_label, '＄INFO(x)')
        remote.edit(402, 'movie')
        remote.flush()
        original = tabs.press('select').panel
        case.read.assert_not_called()
        options = dict(list_id=1, home_scope=lambda: case.scope, snapshot=case.video.preferences.widget_snapshot,
                       read_list=case.read, grant=case.grant, edition=video.CUT, duration=7200, as_of=video.NOW)
        view = remote.saved_details(original, case.home, case.restart, **options)
        self.assertEqual(view.panel.progress, 'Resume at 2:07 · Local')
        self.assertEqual(remote.saved_details(original, case.home, case.restart, **options).state, 'invalid')
        case.read.assert_called_once()
        self.assertEqual(tabs.press('back').card, 0)
        self.assertEqual(remote.saved_details(view.panel, case.home, case.restart, **options).state, 'invalid')
        case.read.assert_called_once()

    def test_cancel_or_change_episode_retires_saved_label_and_old_panel(self):
        self.open(series=True)
        case = self.case
        tabs = SkinTabs(case.home)
        for key in ('right', 'right', 'down'):
            tabs.press(key)
        remote = tabs.active
        remote.edit(403, 'Series')
        card = remote.flush()
        panel = tabs.press('select').panel
        options = dict(list_id=1, home_scope=lambda: case.scope, snapshot=case.video.preferences.widget_snapshot,
                       read_list=case.read, grant=case.grant, edition=video.CUT, duration=7200, as_of=video.NOW)
        for choice, label in ((-1, ''), (0, 'S1E1')):
            self.assertTrue(remote.choose_episode(panel, case.series, lambda _: 1))
            saved = remote.saved_details(remote.panel, case.home, case.restart, **options).panel
            self.assertEqual(saved.progress, 'S1E2 · Resume at 2:07 · Local')
            self.assertEqual(remote.choose_episode(saved, case.series, lambda _: choice), choice == 0)
            panel = remote.panel
            self.assertEqual((panel.episode, panel.progress), (label, ''))
            self.assertEqual(remote.saved_details(saved, case.home, case.restart, **options).state, 'invalid')
        self.assertEqual(case.read.call_count, 2)
        self.assertEqual(tabs.press('back'), card)
        self.assertIsNone(remote.panel)

    def test_saved_home_and_search_agree_on_rewatch_completion_and_tie(self):
        self.open()
        pause = self.case.activity()
        done = replace(pause, completed=True, position=None)
        earlier = video.NOW + (movies.LATER - video.NOW) / 2
        original = self.case.restart._path.read_bytes()
        for pair, label in (
                (TraktProgress(pause, replace(done, at=earlier)), 'Resume at 0:40 · Trakt'),
                (TraktProgress(replace(pause, at=earlier), done), 'Completed'),
                (TraktProgress(pause, done), 'Choose a resume position')):
            with self.subTest(label=label):
                probe = Mock(return_value=pair)
                self.assertEqual(self.panel(as_of=movies.LATER, read_trakt=probe).progress, label)
                self.assertEqual(self.case.view(as_of=movies.LATER, read_trakt=probe).label, label)
                self.assertEqual(probe.call_count, 4)
                self.assertEqual(self.details.return_focus(self.rows), (self.page, 0))
        self.assertEqual(self.case.restart._path.read_bytes(), original)

    def test_older_completion_changed_at_final_probe_withdraws_label(self):
        self.open()
        pause = self.case.activity()
        done = replace(pause, at=video.NOW, completed=True, position=None)
        evidence = TraktProgress(pause, done)
        changed = replace(evidence, completion=replace(done, at=None))
        probe = Mock(side_effect=[evidence, changed])
        self.assertEqual(self.panel(as_of=movies.LATER, read_trakt=probe), DENIED)
        self.assertEqual(probe.call_count, 2)

    def test_episode_comparison_requires_the_chosen_episode_id_on_both_surfaces(self):
        self.open(series=True)
        case = self.case
        episode = choose_episode(self.rows, self.details, case.series, lambda _: 1)
        pause = Activity(*case.scope, case.origin.identity, video.CUT, 7200, video.NOW, 40, True)
        done = replace(pause, at=movies.LATER, completed=True, position=None)
        selected = episode._episode[2]
        for key in (selected, selected + 1, True, None):
            with self.subTest(key=key):
                probe = Mock(return_value=TraktProgress(pause, done, key))
                panel = self.panel(episode=episode, as_of=movies.LATER, read_trakt=probe)
                home = case.view(as_of=movies.LATER, read_trakt=probe)
                if type(key) is int and key == selected:
                    self.assertEqual(panel.progress, 'S1E2 · Completed')
                    self.assertEqual(home.label, panel.progress)
                else:
                    self.assertEqual(panel, DENIED)
                    self.assertEqual(home, shows.DENIED)

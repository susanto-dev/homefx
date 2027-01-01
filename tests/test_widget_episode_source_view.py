"""Saved Video keeps an aired episode current through independent source choice."""
from gc import collect
from unittest import TestCase
from unittest.mock import Mock
from weakref import ref

import test_widget_episode_picker as picker
from tools.widget_source import WidgetSource


class EpisodeSourceViewTests(TestCase):
    def setUp(self):
        case = self.case = picker.VideoEpisodePickerTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        session = case.flow.data.library._session
        self.generation = session.cache_key()
        self.session = session

    def discover(self, selected, change):
        def local(title):
            return [dict(identity=title, authorized=True, generation=self.generation,
                         fixture='/homefx-rehearsal/episode.mkv')]

        def answer(*_):
            change()
            return 0

        self.menu = WidgetSource(self.generation, lambda: False, self.session.cache_key)
        read = Mock(side_effect=local)
        choose = Mock(side_effect=answer)
        result = self.menu.discover(selected, requested=True, local=read, supplied=None, cloud=None,
                                    scope='local', picker=choose)
        read.assert_called_once_with(selected.identity)
        choose.assert_called_once()
        self.assertEqual(self.case.flow.data.calls, [])
        return result

    def test_changed_filtered_choice_cannot_record_the_previous_episode(self):
        for change in (lambda rows: rows.pop(0),
                       lambda rows: rows.reverse(),
                       lambda rows: rows[0].update(trakt_id=801, id='trakt:episode:801'),
                       lambda rows: rows[0].update(watched=True, aired_unwatched=False)):
            with self.subTest(change=change):
                season = self.case.season()
                rows = season.display()['items']
                selected = season.select(0, requested=True)
                self.assertEqual(self.discover(selected, lambda: change(rows)), 'cancelled')
                self.assertEqual(self.menu.recorded, ())
                self.assertFalse(selected.valid())

    def test_returned_all_season_requires_an_aired_choice_even_after_number_confirmation(self):
        season = self.case.season(selection='all')
        flow = self.case.flow
        video, tags = flow.flow.record(season.select(0, requested=True), 98, save=True)
        flow.data.library.clear()
        folder = video.take_folder(flow.read, requested=True, origins=tags)
        flow.data.calls.clear()
        view, focus = folder.display()
        row = view['items'][focus]
        selected = folder.choose_episode(lambda *_: 0, requested=True, episode_number=row['episode'])
        self.assertEqual(self.discover(selected, lambda: row.update(release_status='upcoming', aired_unwatched=False)),
                         'cancelled')
        self.assertEqual(self.menu.recorded, ())
        self.assertEqual(folder.display()[1], focus)

    def test_switching_filters_with_the_same_rows_retires_the_source_choice(self):
        season = self.case.season()
        selected = season.select(0, requested=True)
        view = season.display()
        other = []

        def switch():
            other.append(self.case.page.open_season(0, 1, lambda *_: view, requested=True, episode_filter='all'))

        self.assertEqual(self.discover(selected, switch), 'cancelled')
        self.assertEqual(self.menu.recorded, ())
        self.assertIsNone(season.display())
        self.assertEqual(other[0].select(0, requested=True).identity, selected.identity)

    def _release_page_during_choice(self, replace):
        season = self.case.season()
        selected = season.select(0, requested=True)
        view = season.display()
        page = ref(self.case.page)
        del season

        def release():
            if replace:
                other = self.case.page.open_season(0, 1, lambda *_: view, requested=True, episode_filter='all')
                self.assertIsNotNone(other)
                del other
            del self.case.page
            collect()

        result = self.discover(selected, release)
        self.assertIsNone(page())
        return result

    def test_replaced_choice_stays_retired_after_both_seasons_and_page_are_collected(self):
        self.assertEqual(self._release_page_during_choice(True), 'cancelled')
        self.assertEqual(self.menu.recorded, ())

    def test_unchanged_choice_survives_collection_of_season_and_page(self):
        self.assertEqual(self._release_page_during_choice(False), 'accepted')
        self.assertEqual(len(self.menu.recorded), 1)

    def test_detached_choice_still_checks_the_row_without_retaining_the_folder(self):
        for correction in (True, False):
            with self.subTest(correction=correction):
                season = self.case.season()
                selected = season.select(0, requested=True)
                row = season.display()['items'][0]
                weak = ref(season)
                del season
                collect()
                self.assertIsNone(weak())

                def update():
                    if correction:
                        row.update(trakt_id=404, id='trakt:episode:404')
                    else:
                        row.update(title='Revised name')

                self.assertEqual(self.discover(selected, update), 'cancelled' if correction else 'accepted')
                self.assertEqual(len(self.menu.recorded), int(not correction))

    def test_fresh_progress_reorder_after_stop_still_locates_the_exact_episode(self):
        season = self.case.season()
        selected = season.select(0, requested=True)
        self.assertEqual(self.discover(selected, lambda: None), 'accepted')
        handle = self.menu.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        flow = self.case.flow
        flow.data.pauses.clear()
        flow.data.library.clear()
        fresh = flow.read(*flow.route)
        flow.data.calls.clear()
        self.assertEqual(self.menu.take_focus(handle, flow.route, fresh), 2)
        self.assertEqual(flow.data.calls, [])

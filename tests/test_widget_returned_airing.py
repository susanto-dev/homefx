"""A returned All season keeps future listings visible but not selectable for recording."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_episode_picker as picker
from tools.native_playback import EventResult


class ReturnedAiringTests(TestCase):
    def setUp(self):
        case = self.case = picker.VideoEpisodePickerTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        season = case.season(selection='all')
        for index in (4, 5):
            self.assertIsNone(season.select(index, requested=True))
        flow = case.flow
        video, tags = flow.flow.record(season.select(0, requested=True), 98, save=True)
        flow.data.library.clear()
        self.folder = video.take_folder(flow.read, requested=True, origins=tags)
        self.assertEqual(len(flow.data.calls), 7)
        flow.data.calls.clear()
        self.view, self.focus = self.folder.display()

    def tearDown(self):
        self.assertEqual(self.case.flow.data.calls, [])

    def test_direct_click_and_number_picker_agree_after_stop_without_losing_focus(self):
        self.assertEqual(len(self.view['items']), 7)
        prompt = Mock()
        for index, status in ((4, 'upcoming'), (5, 'unknown_date')):
            with self.subTest(status=status):
                row = self.view['items'][index]
                self.assertEqual(row['release_status'], status)
                self.assertIsNone(self.folder.choose_episode(prompt, requested=True, episode_number=row['episode']))
                self.assertIsNone(self.folder.select(index, requested=True))
        prompt.assert_not_called()
        # All also includes aired rewatches. Keep the previous focus and
        # allow a separate episode to resume from its own measured stop.
        self.assertTrue(self.view['items'][self.focus]['watched'])
        self.assertEqual(self.folder.select(self.focus, requested=True).identity['episode'], 1)
        selected = self.folder.select(2, requested=True)
        video, tags = self.case.flow.flow.record(selected, 143)
        self.assertEqual(video.capture('onPlayBackStopped', origins=tags)(), EventResult.ACCEPTED)
        self.assertEqual(self.folder.display()[1], self.focus)
        self.assertEqual(self.case.page.display()[1], 1)

    def test_release_correction_during_the_final_guard_blocks_a_previously_aired_row(self):
        origin = self.folder._origin
        original = origin._library_guard
        probe = origin._library_guard = Mock(wraps=original)
        self.assertEqual(self.folder.select(2, requested=True).identity['episode'], 3)
        last = probe.call_count
        for status in ('unknown_date', None):
            with self.subTest(status=status):
                probe.reset_mock()

                def correct(status=status):
                    original()
                    if probe.call_count == last:
                        row = self.view['items'][2]
                        if status is None:
                            row.pop('release_status')
                        else:
                            row.update(release_status=status, aired_unwatched=False)

                probe.side_effect = correct
                self.assertIsNone(self.folder.select(2, requested=True))
                self.assertEqual(probe.call_count, last)
                if status is not None:
                    self.assertEqual(self.folder.display()[1], self.focus)
                    self.view['items'][2].update(release_status='aired', aired_unwatched=True)
                else:
                    self.assertIsNone(self.folder.display())

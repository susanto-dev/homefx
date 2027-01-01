"""Keep the Search result when a source check retires just its episode."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_episode_title_details as titles
from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE, local
from tools.skin_episodes import SeriesSnapshot


class SearchSourceRecoveryTests(TestCase):
    def test_explicit_response_keeps_find_cycle_after_episode_replacement(self):
        case = titles.EpisodeTitleRedrawTests()
        case.setUp()
        flow = case.flow
        remote = flow.remote
        remote.press('back')
        first = remote.find_title('Moon')
        result = remote.find_next()
        flow.panel = remote.press('select').panel
        self.assertTrue(flow.choose(None, episode_key=(2, 1), show_titles=True))
        flow.panel = remote.refresh_details(remote.panel).panel
        self.assertEqual(flow.panel.episode_title, titles.PLAIN)

        def replace(*_):
            rows = [dict(aired(2, 1), title='New name'), aired(2, 2)]
            case.case.index.publish(SeriesSnapshot(*case.case.scope, NOW, rows))
            return 0

        self.assertEqual(flow.request(replace), 'cancelled')
        self.assertEqual(flow.source.recorded, ())
        self.assertEqual((remote.panel.episode_title, remote.panel.episode, remote.panel.actions),
                         ('', '', ('Choose episode',)))
        self.assertEqual(flow.request(), 'invalid')
        flow.local.assert_called_once_with(dict(EPISODE, episode=1))
        flow.panel = remote.press('right').panel
        self.assertEqual(flow.panel.title, 'Moon series')
        self.assertTrue(flow.choose(None, episode_key=(2, 2)))
        self.assertEqual(flow.request(), 'accepted')
        self.assertEqual(flow.local.call_args.args[0], dict(EPISODE, episode=2))
        handle = flow.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual(remote.take_focus(handle), result)
        self.assertEqual(remote.find_next(), first)
        flow.lookup.assert_called_once()

    def open_saved(self):
        case = titles.SavedEpisodeTitleTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.tabs = case.tabs
        for key in ('right', 'right', 'down'):
            self.tabs.press(key)
        remote = self.tabs.active
        remote.edit(403, 'Series')
        self.card = remote.flush()
        view = case.choose()
        self.panel = case.flow.refresh(view.panel, list_id=1).panel
        self.assertEqual(self.panel.progress, 'S1E2 · Resume at 2:07 · Local')
        self.reader = Mock(side_effect=lambda title: [local(title)])
        return case.case

    def request(self, prompt):
        return self.tabs.video.request(self.panel, requested=True, scope='local', local=self.reader, prompt=prompt)

    def test_back_keeps_resume_but_corrected_episode_clears_it_without_another_saved_read(self):
        data = self.open_saved()
        self.assertEqual(self.request(lambda _: -1), ('cancelled', None))
        self.assertIs(self.tabs.active.panel, self.panel)

        def rename(_):
            data.snapshot.series[1]['title'] = 'Revised'
            return 0

        self.assertEqual(self.request(rename), ('cancelled', None))
        show = self.tabs.active.panel
        self.assertEqual((show.title, show.progress, show.episode_title, show.actions),
                         ('Series', '', '', ('Choose episode',)))
        self.assertEqual(self.request(self.fail), ('invalid', None))
        self.assertEqual(self.reader.call_count, 2)
        self.assertEqual(self.tabs.press('back'), self.card)
        data.read.assert_called_once()
        data.restart.read.assert_called_once()

    def test_withdrawal_during_episode_check_cannot_restore_a_lost_result(self):
        data = self.open_saved()

        def withdraw():
            data.home.rows._snapshot().revoke(1)
            return data.snapshot

        data.series.side_effect = withdraw
        self.assertIsNone(self.request(self.fail)[1])
        self.assertIsNone(self.tabs.active.panel)
        self.reader.assert_not_called()
        self.assertEqual(self.tabs.video._source.recorded, ())

    def test_list_withdrawal_while_picker_open_removes_progress_before_the_next_key(self):
        data = self.open_saved()

        def withdraw(_):
            data.home.rows._snapshot().revoke(1)
            return 0

        self.assertIsNone(self.request(withdraw)[1])
        self.assertIsNone(self.tabs.active.panel)
        self.assertEqual(self.tabs.video._source.recorded, ())
        self.assertEqual(self.tabs.press('right').state, 'selection_lost')
        self.assertEqual(self.tabs.press('right').state, 'input')
        data.read.assert_called_once()

    def test_corrected_episode_is_retired_even_when_back_closes_the_picker(self):
        for answer in (-1, None):
            with self.subTest(answer=answer):
                data = self.open_saved()

                def correct(_):
                    data.snapshot.series[1]['title'] = 'Changed'
                    return answer

                self.assertEqual(self.request(correct), ('cancelled', None))
                show = self.tabs.active.panel
                self.assertEqual((show.episode, show.episode_title, show.progress), ('', '', ''))
                self.assertEqual(self.tabs.press('right').panel.actions, ('Choose episode',))
                self.assertEqual(self.tabs.press('back'), self.card)
                data.read.assert_called_once()
                data.restart.read.assert_called_once()
                self.assertEqual(self.tabs.video._source.recorded, ())

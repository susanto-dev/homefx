"""Choose another visible saved title after a measured stop on a long list."""
from unittest import TestCase
from unittest.mock import patch

import test_widget_returned_page as returned
import test_widget_tagged_restart as restart
from tools import list_origin
from tools.list_origin import ListOrigin, ShowOrigin


class BrowseReturnedPageTests(TestCase):
    def setUp(self):
        self.flow = returned.ReturnedPageTests()
        self.addCleanup(self.flow.doCleanups)
        self.flow.setUp()
        self.data = self.flow.case

    def test_page_100_reopens_an_independent_stop_without_another_membership_read(self):
        flow, data = self.flow, self.data
        flow.open(total=2000)
        view = data.reopen().widget_list_page(data.ref, 100)
        neighbour = ListOrigin(data.ref, view, 1)
        other = '/homefx-rehearsal/neighbour.mkv'
        data.write(restart.Recording(data, neighbour, file=other), position=143)
        data.items[-20] = dict(type='show', show=dict(ids=dict(trakt=2000), title='Synthetic show'))
        data.items[-20:] = reversed(data.items[-20:])
        data.calls.clear()

        page = flow.reopen(browse=True)
        flow.read.assert_called_once_with(data.ref, 100)
        self.assertEqual(sum('/items?' in path for path in data.calls), 20)
        data.calls.clear()
        with patch.object(list_origin, '_identity', wraps=list_origin._identity) as parse:
            view, focus = page.display()
            self.assertEqual((view['page'], focus), (100, 0))
            self.assertIsNone(page.select(18, requested=False))
            show = page.select(19, requested=True)
            self.assertIs(type(show), ShowOrigin)
            self.assertEqual((show._page, show._item[:2]), (100, ('show', 2000)))
            self.assertEqual(page.select(focus, requested=True).identity, flow.origin.identity)
            movie = page.select(18, requested=True)
            self.assertEqual((movie._page, movie.identity), (100, neighbour.identity))
            parse.assert_not_called()

        self.assertEqual(flow.first.widget.discover(show, requested=True, local=flow.first.reader,
                                                    picker=self.fail), 'invalid')
        flow.first.reader.assert_called_once()
        flow.first.record.assert_called_once()
        replay = restart.Recording(data, movie, file=other)
        replay.reader.assert_called_once_with(movie.identity)
        self.assertEqual(replay.decide(), ('resume', 143))
        replay.position.return_value = 143
        self.assertTrue(replay.land())
        self.assertEqual(data.calls, [])
        self.assertIsNone(flow.reopen(browse=True))
        flow.read.assert_called_once()

    def test_browse_requires_the_stopped_movie_to_remain_on_its_page(self):
        self.flow.open(total=42)
        self.assertIsNone(self.flow.reopen(browse=1))
        self.flow.read.assert_not_called()
        self.data.items.reverse()
        self.assertIsNone(self.flow.reopen(browse=True))
        self.flow.spent()

    def test_replaced_sibling_page_or_access_invalidates_the_choice(self):
        for change in ('row', 'page', 'access'):
            with self.subTest(change=change):
                self.flow.open(total=60)
                page = self.flow.reopen(browse=True)
                view, index = page.display()
                self.assertEqual(index, 19)
                if change == 'row':
                    view['items'][1], view['items'][2] = view['items'][2], view['items'][1]
                elif change == 'page':
                    view['page'] = 2
                else:
                    self.data.preferences.clear_all()
                self.assertIsNone(page.select(0, requested=True))
                self.assertIsNone(page.display())
                self.flow.first.record.assert_called_once()

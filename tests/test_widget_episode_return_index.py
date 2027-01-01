"""Reuse the validated season only across the same tagged Video return."""
from unittest import TestCase
from unittest.mock import patch

import test_widget_returned_folder as returned
from tools import episode_origin


class EpisodeReturnIndexTests(TestCase):
    def recording(self):
        case = returned.ReturnedFolderTests()
        self.addCleanup(case.doCleanups)
        case.open(season=True)
        return case

    def test_one_full_index_from_tagged_stop_to_distant_episode_focus(self):
        case = self.recording()
        read = case.read.side_effect

        def season(*route):
            view = read(*route)
            sample = next(item for item in view['items'] if item['episode'] == 3)
            view['items'] = [dict(sample, episode=n, trakt_id=n + 100, id=f'trakt:episode:{n + 100}')
                             for n in range(5000, 0, -1)]
            return view

        case.read.side_effect = season
        with patch.object(episode_origin, '_series_rows', wraps=episode_origin._series_rows) as index:
            folder = case.folder()
            view, focus = folder.display()
            self.assertEqual((focus, view['items'][focus]['episode']), (4997, 3))
            index.assert_called_once_with(view['items'])
            self.assertEqual(folder.select(4999, requested=True).identity['episode'], 1)
            self.assertEqual([len(call.args[0]) for call in index.call_args_list], [5000, 1])
        self.assertEqual(len(case.calls), 7)
        case.read.assert_called_once_with(*case.current._source)
        self.assertIsNone(case.folder())

    def test_change_after_location_cannot_replace_the_returned_projection(self):
        for mutation in ('guard', 'order', 'identifier', 'status'):
            with self.subTest(mutation=mutation):
                case = self.recording()
                adapter = case.widget._menu.local_adapter._adapter
                locate = adapter.return_index
                found = []

                def change(source, view, **options):
                    target = locate(source, view, **options)
                    found.append(target is not None)
                    items = view['items']
                    if mutation == 'guard':
                        view['guard'] = lambda: None
                    elif mutation == 'order':
                        items.reverse()
                    elif mutation == 'identifier':
                        items[0].update(trakt_id=999, id='trakt:episode:999')
                    else:
                        items[0].update(watched=True, aired_unwatched=False)
                    return target

                with patch.object(adapter, 'return_index', side_effect=change):
                    self.assertIsNone(case.folder())
                self.assertEqual(found, [True])
                self.assertIsNone(case.folder())
                case.read.assert_called_once()

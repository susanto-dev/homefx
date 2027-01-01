"""Drop a saved Video list when the remote consumes its one landing check."""
from gc import collect
from unittest import TestCase
from weakref import ref

import test_skin_completion_landing as completion
import test_skin_saved_stop as stops
from tools.native_playback import EventResult
from tools.skin_resume import observe_landing


class RowMarker:
    pass


class SavedLandingMemoryTests(TestCase):
    def open(self, **options):
        case = self.case = stops.SavedStopTests()
        self.addCleanup(case.doCleanups)
        flow = case.open(**options)
        flow.start()
        self.markers = []

        def read_list(key):
            data = flow.case.read(key)
            items = data['items']
            if options.get('later'):
                items.extend(dict(kind='show', trakt_id=i, id=f'trakt:show:{i}', title='Other',
                                  item_ref=f'{i:064x}', playable=False, watched=None)
                             for i in range(100, 2100 - len(items)))
            items[-1]['marker'] = marker = RowMarker()
            self.markers.append(ref(marker))
            return data

        self.assertEqual(flow.decide(read_list=read_list), ('resume', 127))
        collect()
        self.assertEqual([marker() is not None for marker in self.markers], [False, True])
        return flow

    def test_full_later_page_released_before_fresh_stop_and_return(self):
        flow = self.open(later=True)
        self.assertEqual(flow.handle.sample(127, 7200)(), EventResult.ACCEPTED)
        self.assertTrue(flow.video.landing(flow.handle, 1))
        collect()
        self.assertEqual([marker() for marker in self.markers], [None, None, None])
        self.case.finish(40)
        self.assertTrue(self.case.save())
        self.assertEqual(flow.case.video.load().position, 40)
        self.assertEqual(flow.video.take_focus(flow.handle), flow.card)

    def test_missed_search_landing_releases_the_list_without_enabling_a_retry(self):
        flow = self.open(search=True)
        self.assertEqual(flow.handle.sample(0, 7200)(), EventResult.ACCEPTED)
        self.assertFalse(flow.video.landing(flow.handle, 1))
        collect()
        self.assertEqual([marker() for marker in self.markers], [None, None])
        self.assertEqual(flow.handle.sample(127, 7200)(), EventResult.ACCEPTED)
        self.assertFalse(flow.video.landing(flow.handle, 2))
        self.case.finish(40)
        self.assertFalse(self.case.save())
        self.case.unchanged()
        self.assertEqual(flow.video.take_focus(flow.handle), flow.card)

    def test_unrelated_handle_cannot_discard_pending_completion_landing(self):
        review = completion.SavedCompletionLandingTests()
        self.addCleanup(review.doCleanups)
        flow = review.open(search=True, series=True)
        self.assertFalse(observe_landing(flow.video._source, flow.case.video.handle, 1))
        review.land()
        flow.event('onPlayBackStopped')
        self.assertEqual(flow.video.take_focus(flow.handle), flow.card)

    def test_stop_before_sample_releases_list_only_on_delivered_return(self):
        flow = self.open(later=True)
        stop = flow.handle.callback('onPlayBackStopped')
        self.assertIsNone(flow.video.take_focus(flow.handle))
        collect()
        self.assertIsNotNone(self.markers[-1]())
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertEqual(flow.video.take_focus(flow.handle), flow.card)
        collect()
        self.assertEqual([marker() for marker in self.markers], [None, None])
        self.assertFalse(flow.video.landing(flow.handle, 1))
        self.case.unchanged()

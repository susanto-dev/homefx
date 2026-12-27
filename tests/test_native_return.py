"""Return a position only to the matching, still-current Continue view."""
import unittest
from unittest.mock import Mock

from test_native_next import evidence
from test_native_playback import EPISODE, MOVIE, RecordingPlayer
from test_native_selection import source
from tools.native_origin import ContinueOrigin
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


REF = 'a' * 64


def view(guard=lambda: None):
    return dict(items=[dict(EPISODE, trakt_id=17, playable=False, item_ref='b' * 64)], guard=guard)


class RecordingReturnTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.generation = 4
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: self.generation)
        self.guard = Mock(return_value=None)
        self.origin = ContinueOrigin(REF, view(self.guard), 0)

    def start(self):
        result = self.session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0, origin=self.origin)
        self.assertEqual(result, PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        return self.session.current

    def test_origin_mismatch_and_revocation_block_dispatch(self):
        picker = Mock(return_value=0)
        for origin in (self.origin, Mock(spec=ContinueOrigin)):
            self.assertEqual(self.session.choose(MOVIE, [source()], picker, origin=origin),
                             PlaybackResult.INVALID_INPUT)
        picker.assert_not_called()

        def revoke(_):
            self.guard.side_effect = RuntimeError()
            return 0

        for select in (revoke, picker):
            result = self.session.choose(EPISODE, [source(identity=EPISODE)], select, origin=self.origin)
            self.assertEqual(result, PlaybackResult.CANCELLED)
        picker.assert_not_called()
        self.assertEqual(self.player.items, [])

    def test_return_cannot_overlap_search_or_be_replayed(self):
        previous = self.start()
        nested = []

        def search():
            self.session.callbacks.callback('onPlayBackStopped')()
            nested.append(self.session.return_index(previous, REF, view()))
            return 'cancelled'

        self.assertIsNone(self.session.return_index(previous, REF, view()))
        self.session.controls.search_subtitles(search, requested=True)
        self.assertEqual(nested, [None])
        self.assertEqual(self.session.return_index(previous, REF, view()), 0)
        self.assertIsNone(self.session.return_index(previous, REF, view()))

    def test_return_guard_excludes_reentry_and_detects_owner_loss(self):
        previous = self.start()
        self.session.callbacks.callback('onPlayBackError')()
        attempts = []

        def guard():
            attempts.append(self.session.return_index(previous, REF, view()))
            attempts.append(self.session.choose(MOVIE, [source()], lambda _: 0))
            self.generation += 1

        self.assertIsNone(self.session.return_index(previous, REF, view(guard)))
        self.assertEqual(attempts, [None, PlaybackResult.ALREADY_ATTEMPTED])
        self.assertEqual(len(self.player.items), 1)

    def test_final_owner_probe_cannot_return_a_superseded_position(self):
        owner = Mock(return_value=4)
        self.session = RecordingSession(self.player, 4, lambda: False, owner)
        previous = self.start()
        self.session.callbacks.callback('onPlayBackEnded')()

        def reorder():
            fresh['items'].reverse()
            owner.side_effect = None
            return 4

        def guard():
            owner.side_effect = reorder

        fresh = view(guard)
        fresh['items'].append(dict(MOVIE, playable=False, item_ref='c' * 64))
        self.assertIsNone(self.session.return_index(previous, REF, fresh))
        self.assertEqual(fresh['items'][0]['kind'], 'movie')

    def test_pending_successor_and_late_return_cannot_steal_focus(self):
        first = self.start()
        self.session.callbacks.callback('onPlayBackEnded')()
        self.assertTrue(self.session.offer_next(first, evidence(), lambda _: True, evidence))
        self.assertIsNone(self.session.return_index(first, REF, view()))
        second = self.start()
        self.session.callbacks.callback('onPlayBackError')()
        self.assertIsNone(self.session.return_index(first, REF, view()))
        self.assertEqual(self.session.return_index(second, REF, view()), 0)

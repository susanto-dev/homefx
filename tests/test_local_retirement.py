"""A verified completion can retire only the same measured local pause."""
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock

import test_local_restart as stops
from tools.episode_origin import EpisodeOrigin
from tools.native_playback import EventResult


LATER = stops.NOW + timedelta(minutes=1)


class LocalRetirementTests(TestCase):
    def setUp(self):
        self.data = stops.LocalRestartTests()
        self.addCleanup(self.data.doCleanups)
        self.data.setUp()

    def pause(self, origin=None):
        self.data.start(origin=origin)
        self.data.stop()
        self.assertTrue(self.data.save())

    def finish(self, event='onPlayBackEnded', *, duration=7200, **kwargs):
        self.data.start(position=None, **kwargs)
        if duration:
            self.assertEqual(self.data.handle.sample(duration - 1, duration)(), EventResult.ACCEPTED)
        if event:
            self.assertEqual(self.data.handle.callback(event)(), EventResult.ACCEPTED)

    def retire(self, *, edition=stops.CUT, at=LATER, policy=lambda: True):
        data = self.data
        with data.menu._lock:
            return data.restart._retire(data.menu, data.handle, edition=edition, at=at, current=policy)

    def test_newer_watched_end_retires_pause_and_blocks_delayed_replacement_after_reopen(self):
        self.pause()
        self.finish()
        self.assertTrue(self.retire())
        self.assertTrue(self.retire())
        self.assertIsNone(self.data.load())
        self.data.restart = self.data.reopen_checkpoint()
        self.data.start(position=1500)
        self.data.stop()
        self.assertFalse(self.data.save(stops.NOW))
        self.assertFalse(self.data.save(LATER))
        self.assertIsNone(self.data.load())
        self.assertTrue(self.data.save(LATER + timedelta(seconds=1)))
        self.assertEqual(self.data.load().position, 1500)

    def test_verified_stop_can_retire_but_timestamp_ties_and_older_decisions_cannot(self):
        self.pause()
        self.finish('onPlayBackStopped')
        for at in (stops.NOW, stops.NOW - timedelta(seconds=1), LATER.replace(tzinfo=None)):
            self.assertFalse(self.retire(at=at))
            self.assertEqual(self.data.load().position, 2700)
        self.assertTrue(self.retire())
        self.assertIsNone(self.data.load())

    def test_unmatched_edition_duration_or_fixture_leaves_pause_intact(self):
        self.finish()
        self.assertFalse(self.retire())
        self.pause()
        self.finish()
        self.assertFalse(self.retire(edition='different'))
        self.finish(duration=7300)
        self.assertFalse(self.retire())
        self.finish(fixture='/homefx-rehearsal/two.mkv')
        self.assertFalse(self.retire())
        self.assertEqual(self.data.load().position, 2700)

    def test_same_episode_coordinates_under_another_id_cannot_clear_a_stop(self):
        data = stops.episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        route = data.ref, data.item, 1, 'aired_unwatched'
        view = data.library.widget_episodes(*route)
        first = EpisodeOrigin(route, view, 0)
        self.pause(first)
        item = view['items'][0]
        item.update(trakt_id=900, id='trakt:episode:900')
        other = EpisodeOrigin(route, view, 0)
        self.assertEqual(first.identity, other.identity)
        self.finish(origin=other)
        self.assertFalse(self.retire())
        self.assertEqual(self.data.load(identity=first.identity, episode_id=first._item[-1]).position, 2700)

    def test_policy_must_still_approve_after_view_revalidation(self):
        self.pause()
        self.finish()
        policy = Mock(return_value=True)
        previous = self.data.movie._guard

        def withdraw():
            policy.return_value = False
            return previous()

        self.data.movie._guard = withdraw
        self.assertFalse(self.retire(policy=policy))
        policy.assert_called_once_with()
        self.assertFalse(self.retire(policy=lambda: 1))
        self.assertEqual(self.data.load().position, 2700)

    def test_cannot_retire_on_missing_evidence_or_unsettled_callbacks(self):
        self.pause()
        self.finish(duration=None)
        self.assertFalse(self.retire())
        self.finish('onPlayBackError')
        self.assertFalse(self.retire())
        self.finish(event=None)
        self.data.handle.callback('onPlayBackStopped')
        self.assertFalse(self.retire())
        self.finish()
        self.data.handle.callback('onPlayBackPaused')
        self.assertFalse(self.retire())
        self.assertEqual(self.data.load().position, 2700)

    def test_switched_profile_changed_file_and_consumed_focus_cannot_commit(self):
        self.pause()
        self.finish()
        owner = self.data.owner
        self.data.owner = ('changed', 4)
        self.assertFalse(self.retire())
        self.data.owner = owner
        self.data.menu._local.items.clear()
        self.assertFalse(self.retire())
        self.finish()
        self.data.menu.take_focus(self.data.handle, self.data.ref, self.data.view)
        self.assertFalse(self.retire())
        self.assertEqual(self.data.load().position, 2700)

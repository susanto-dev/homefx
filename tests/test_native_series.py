"""Offline series evidence may veto a known pair but cannot propose one."""
from copy import deepcopy
from datetime import datetime, timezone
import unittest

from test_native_next import NEXT, evidence
from test_native_playback import EPISODE
from tools.native_series import reconcile_snapshot


def row(identity, watched, ident):
    return dict(kind='episode', show_id=identity['show_trakt_id'], trakt_id=ident,
                season=identity['season'], episode=identity['episode'],
                release_at=datetime(2026, 1, 1, tzinfo=timezone.utc), release_status='aired',
                watched=watched, aired_unwatched=not watched, progress=0, last_played=None)


class SeriesEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.completed = row(EPISODE, True, 31)
        self.successor = row(NEXT, False, 32)
        self.rows = [self.successor, self.completed]

    def test_cross_season_pair_returns_only_detached_evidence(self):
        previous, following = dict(EPISODE), dict(NEXT)
        before = deepcopy(self.rows)
        result = reconcile_snapshot(previous, following, 4, self.rows)
        self.assertEqual(self.rows, before)
        previous.clear()
        following.clear()
        self.successor.clear()
        self.assertEqual(result, (evidence(), (31, 32)))

    def test_no_inference_or_loose_identity_equality(self):
        for previous, following, generation in (
                (EPISODE, None, 4), (None, NEXT, 4), (EPISODE, NEXT, 4.0),
                (dict(EPISODE, season=2.0), NEXT, 4), (EPISODE, dict(NEXT, episode=True), 4),
                (EPISODE, dict(NEXT, title='Extra'), 4)):
            with self.subTest(previous=previous, following=following, generation=generation):
                self.assertIsNone(reconcile_snapshot(previous, following, generation, self.rows))

    def test_only_the_exact_aired_watched_and_unwatched_pair_counts(self):
        for index, changes in (
                (1, dict(episode=2)), (1, dict(watched=False, aired_unwatched=True)),
                (1, dict(release_status='upcoming')), (0, dict(episode=2)),
                (0, dict(watched=True, aired_unwatched=False)),
                (0, dict(release_status='upcoming', aired_unwatched=False)),
                (0, dict(watched=0)), (1, dict(watched=1)), (0, dict(episode=True)),
                (0, dict(show_trakt_id=NEXT["show_trakt_id"] + 1)),
                (1, dict(show_trakt_id=True)),
                (1, dict(trakt_id=True)), (0, dict(trakt_id=2**63)),
                (0, dict(aired_unwatched=False)), (1, dict(progress=10**400))):
            with self.subTest(index=index, changes=changes):
                rows = deepcopy(self.rows)
                rows[index].update(changes)
                self.assertIsNone(reconcile_snapshot(EPISODE, NEXT, 4, rows))

    def test_earlier_gap_or_ambiguous_snapshot_vetoes_offer(self):
        earlier = row(dict(EPISODE, episode=1), False, 30)
        for extra in (earlier, dict(earlier, watched=None, aired_unwatched=False),
                      dict(earlier, release_status='unknown_date', aired_unwatched=False),
                      dict(earlier, watched=True, aired_unwatched=False, show_id=99),
                      dict(earlier, trakt_id=31), dict(self.successor, trakt_id=33), None):
            with self.subTest(extra=extra):
                self.assertIsNone(reconcile_snapshot(EPISODE, NEXT, 4, self.rows + [extra]))
        for rows in (None, [], [self.completed], [self.successor], tuple(self.rows)):
            with self.subTest(rows=rows):
                self.assertIsNone(reconcile_snapshot(EPISODE, NEXT, 4, rows))

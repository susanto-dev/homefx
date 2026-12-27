"""Two synthetic accounts with the same local generation and separate stores."""
import unittest
from unittest.mock import Mock, patch

import test_account_assembly_workflows as fixtures
from test_debrid_readiness import DebridFixture, PROVIDER
from test_direct_readiness_journey import ACCOUNT, EPISODE, MEDIA, RESOLVED, SOURCE, YES
from resources.lib.playback import PlaybackResult
from tools.direct_session import DirectRecordingSession


class DirectProfileJourneyTests(DebridFixture, unittest.TestCase):
    def test_misrouted_confirmation_is_spent_before_resolution_in_either_profile(self):
        other = fixtures.AccountAssemblyWorkflows()
        other.setUp()
        self.addCleanup(other.doCleanups)
        with patch.object(self, 'fixture', other):
            self.login('second')
            second = self.snapshot()
        self.assertNotEqual(self.fixture.profile, other.profile)
        self.assertNotEqual(self.initial.tokens.access_token, second.tokens.access_token)
        self.assertEqual(self.initial.generation, second.generation)

        player = Mock(return_value=True)
        first = DirectRecordingSession(self.open().session, player, lambda: False)
        target = DirectRecordingSession(other.assemble(PROVIDER, self.network).session, player, lambda: False)
        confirm = Mock(return_value=YES)
        self.network.responses.append(ACCOUNT)
        state, choice, generation = first.prepare(EPISODE, SOURCE, confirm)
        self.assertEqual((state, generation), ('ready', second.generation))
        before = len(self.network.calls)
        for recording in (target, first):
            self.assertEqual(recording.play(choice, EPISODE, generation), PlaybackResult.SOURCE_MISSING)
            self.assertEqual(len(self.network.calls), before)
            player.assert_not_called()

        self.network.responses.extend([ACCOUNT, RESOLVED])
        state, fresh, generation = target.prepare(EPISODE, SOURCE, confirm)
        self.assertEqual((state, generation, confirm.call_count), ('ready', second.generation, 2))
        self.assertEqual(target.play(fresh, EPISODE, generation), PlaybackResult.ACCEPTED)
        self.assertEqual(len(self.network.calls), before + 2)
        request = b''.join(self.network.sockets[-1].sent)
        self.assertTrue(request.startswith(b'POST /rest/1.0/unrestrict/link '))
        self.assertIn(b'Bearer synthetic-access-second', request)
        player.assert_called_once_with(MEDIA, EPISODE, 0)

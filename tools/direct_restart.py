"""One private, synthetic provider profile. Never persist a link or replay a POST."""
from tools.direct_selection import _fixture_link
from tools.cloud_selection import CloudReads
from tools.private_checkpoint import PrivateCheckpoint
from resources.lib.debrid_auth import AuthError
from resources.lib.debrid_client import DebridError, Download
from resources.lib.playback_events import _integer


class DirectRestart(PrivateCheckpoint):
    """Wrap the memory-backed provider used by DirectRecordingSession.

    The harness supplies one private directory per account store. Its durable
    generation identifies a grant within that store. An interrupted resolution
    cannot be reconciled by login, a new confirmation or a downloads listing.
    No reset is offered without trustworthy provider evidence.
    """

    def __init__(self, profile, session):
        self._session = session
        self._host_cancelled = None
        super().__init__(profile, 'simulated-resolution.json',
                         lambda: ('synthetic_provider', session.status()['generation']))

    def for_host(self, cancelled):
        """Share this journal but never refresh credentials from the saved Video picker."""
        if not callable(cancelled):
            raise ValueError('invalid_host_guard')
        guarded = DirectRestart(self._path.parent, self._session)
        guarded._host_cancelled = cancelled
        return guarded

    def current_generation(self):
        return self._session.current_generation()

    def status(self):
        return self._session.status()

    def account(self, *, expected_generation):
        if self.recovery() != 'idle':
            raise AuthError('resolution_unavailable')
        session = self._session
        if self._host_cancelled is not None:
            session = self.cloud_reads(expected_generation, self._host_cancelled)
        return session.account(expected_generation=expected_generation)

    def cloud_reads(self, generation, cancelled):
        """Block a pending resolution even during a multi-page traversal."""
        return CloudReads(self._session, generation,
                          lambda: self.recovery() != 'idle' or cancelled() is not False)

    @staticmethod
    def _state(identity, row):
        if row == ['v1']:
            return 'idle'
        if (type(row) is not list or len(row) != 4 or row[:2] != ['v1', 'pending']
                or type(row[2]) is not str or not _integer(row[3], 1)):
            return 'unavailable'
        return 'uncertain' if tuple(row[2:]) == identity else 'stale'

    def recovery(self, *, expected_generation=None):
        """Check the journal and optional grant together without a provider read."""
        def inspect(identity, row):
            if expected_generation is not None and (
                    not _integer(expected_generation, 1) or identity[1] != expected_generation):
                return 'stale'
            return self._state(identity, row)

        return self._transaction(inspect)

    def unrestrict(self, link, *, expected_generation, cancelled):
        """Spend a confirmed synthetic request through the original grant guards."""
        if not _fixture_link(link):
            raise AuthError('invalid_fixture')
        submitted = False

        def resolve(identity, row):
            nonlocal submitted
            if self._state(identity, row) != 'idle':
                return 'blocked'
            if not _integer(expected_generation, 1) or expected_generation != identity[1]:
                raise AuthError('session_changed')
            self._save(['v1', 'pending', *identity])
            submitted = True
            try:
                result = self._session.unrestrict(link, expected_generation=expected_generation,
                                                  cancelled=cancelled)
            except AuthError:
                # The provider session translates post-dispatch grant loss
                # to uncertain. An AuthError here is a local refusal.
                self._save(['v1'])
                raise
            except DebridError as error:
                if error.kind in ('service', 'rate_limit', 'permission', 'reauthenticate'):
                    self._save(['v1'])
                raise
            if type(result) is not Download:
                raise DebridError('uncertain')
            self._save(['v1'])
            return result

        result = self._transaction(resolve)
        if type(result) is Download:
            return result
        if submitted:
            raise DebridError('uncertain')
        raise AuthError('resolution_unavailable')

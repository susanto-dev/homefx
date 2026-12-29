"""One private, synthetic provider profile. Never persist a link or replay a POST."""
from secrets import token_hex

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

    def account(self, *, expected_generation, cancelled=None):
        state = self.recovery(cancelled=cancelled)
        if state == 'changed':
            raise AuthError('session_changed')
        if state == 'cancelled':
            raise AuthError('cancelled')
        if state != 'idle':
            raise AuthError('resolution_unavailable')
        session = self._session
        if self._host_cancelled is not None:
            session = self.cloud_reads(expected_generation, self._host_cancelled)
        return session.account(expected_generation=expected_generation)

    def cloud_reads(self, generation, cancelled):
        """Block a pending resolution even during a multi-page traversal."""
        def blocked():
            # Skip the view probe for an existing barrier. A probe can itself
            # run another session, so check its durable outcome before the GET.
            return (self.recovery(expected_generation=generation) != 'idle'
                    or cancelled() is not False
                    or self.recovery(expected_generation=generation) != 'idle')

        return CloudReads(self._session, generation, blocked)

    @staticmethod
    def _state(identity, row):
        if row == ['v1']:
            return 'idle'
        if (type(row) is not list or len(row) not in (4, 5) or row[1] != 'pending'
                or type(row[2]) is not str or not _integer(row[3], 1)):
            return 'unavailable'
        if len(row) == 4:
            if row[0] != 'v1':
                return 'unavailable'
        elif (row[0] != 'v2' or type(row[4]) is not str or len(row[4]) != 32
              or any(c not in '0123456789abcdef' for c in row[4])):
            return 'unavailable'
        return 'uncertain' if tuple(row[2:4]) == identity else 'stale'

    def recovery(self, *, expected_generation=None, cancelled=None):
        """Check the journal and optional grant together without a provider read."""
        def inspect(identity, row):
            if expected_generation is not None and (
                    not _integer(expected_generation, 1) or identity[1] != expected_generation):
                return 'stale'
            state = self._state(identity, row)
            # Cancellation may arrive while waiting for the journal. Poll
            # before releasing an idle reservation so a nested picker cannot
            # slip in an unacknowledged resolution during this final check.
            if state == 'idle' and cancelled is not None:
                # A slow journal read can cross the refresh margin. Account
                # preparation alone may refresh, never a confirmation check.
                status = self._session.status()
                if (status['generation'] != identity[1]
                        or expected_generation is not None and status['state'] != 'ready'):
                    return 'changed'
                try:
                    stop = cancelled()
                except Exception:
                    return 'unavailable'
                if stop is not False:
                    return 'cancelled' if stop is True else 'unavailable'
                # The shutdown poll can itself switch the provider account.
                try:
                    self._session._ready_generation(identity[1])
                except AuthError as error:
                    return 'changed' if error.args == ('session_changed',) else 'unavailable'
            return state

        return self._transaction(inspect)

    def unrestrict(self, link, *, expected_generation, cancelled):
        """Spend a confirmed synthetic request through the original grant guards."""
        if not _fixture_link(link):
            raise AuthError('invalid_fixture')
        # Commit before dispatch, then release the SQLite reservation. Another
        # picker can observe the marker even while the provider is busy.
        marker = None

        def reserve(identity, row):
            nonlocal marker
            if self._state(identity, row) != 'idle':
                return False
            if not _integer(expected_generation, 1) or expected_generation != identity[1]:
                raise AuthError('session_changed')
            marker = ['v2', 'pending', *identity, token_hex(16)]
            self._save(marker)
            return True

        if self._transaction(reserve) is not True:
            raise AuthError('resolution_unavailable')

        def clear(identity, row):
            # A definitive refusal can disconnect the original grant. Compare
            # the whole reservation, including its unique attempt, before
            # clearing. A successful download also needs the original owner.
            if (self._state(identity, row) not in ('uncertain', 'stale') or row != marker
                    or (success and tuple(marker[2:4]) != identity)):
                return False
            self._save(['v1'])
            return True

        success = False
        try:
            result = self._session.unrestrict(link, expected_generation=expected_generation,
                                              cancelled=cancelled)
        except AuthError:
            # The session maps grant loss after dispatch to uncertain.
            if self._transaction(clear) is not True:
                raise DebridError('uncertain') from None
            raise
        except DebridError as error:
            if (error.kind in ('service', 'rate_limit', 'permission', 'reauthenticate')
                    and self._transaction(clear) is not True):
                raise DebridError('uncertain') from None
            raise
        except Exception:
            # No unclassified failure proves that the provider did nothing.
            raise DebridError('uncertain') from None
        if type(result) is not Download:
            raise DebridError('uncertain')
        success = True
        if self._transaction(clear) is not True:
            raise DebridError('uncertain')
        return result

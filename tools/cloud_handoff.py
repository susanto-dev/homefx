"""One explicit, already playable synthetic cloud download. No resolution or fallback."""
from dataclasses import dataclass

from tools.cloud_selection import CloudReads, cloud_choice
from tools.direct_media import _FileBinding
from tools.direct_restart import DirectRestart
from resources.lib.debrid_session import Session
from tools.direct_readiness import check_account, recheck
from tools.native_session import RecordingSession
from tools.native_playback import _blocked_owner


class _Recorder(_FileBinding):
    """Use an opaque local fixture key for the native session, never a real file."""

    def __init__(self, player, ident):
        super().__init__(player, player.getPlayingFile)
        self._ident = ident
        self.key = '/homefx-rehearsal/' + ident + '.mkv'

    def play(self, *, item):
        if item != self.key:
            raise ValueError('invalid_cloud_fixture')
        # cloud_choice has checked this exact URL in both complete snapshots.
        return self._player.play(item='https://cdn.example/private/' + self._ident)

    def playing_file(self):
        value = self._observe_file()
        if type(value) is str and value == 'https://cdn.example/private/' + self._ident:
            return self.key
        return None


@dataclass(frozen=True, repr=False)
class CloudFixture:
    """Opt-in recording dependencies for one account/profile epoch.

    Use a new opaque object on every switch, even at the same generation.
    current_owner and authorized must be non-pumping local observations.
    These snapshots cannot reserve a grant or detect a concurrent change
    after the recorder call begins. The account read is not proof of rights.
    """

    player: object
    owner: object
    current_owner: object
    authorized: object

    def __post_init__(self):
        if (type(self.owner) is not object or not callable(self.current_owner)
                or not callable(self.authorized) or not callable(getattr(self.player, 'play', None))
                or not callable(getattr(self.player, 'getPlayingFile', None))):
            raise ValueError('invalid_cloud_fixture')


def prepare_cloud(fixture, session, identity, title, generation, reference, cancelled, current_generation, confirm):
    """Only inside the source menu reservation, after its explicit choice.

    Read the fabricated account and check the same existing download across
    confirmation. The provider must never resolve, create or retry a link.
    """
    # Both provider wrappers retain this guard for every page of both
    # traversals. Once the dialog returns, also require ongoing rights.
    # The caller checks the live row through dispatch. Playback may outlive
    # that row, but still requires the original owner and ongoing rights.
    prompted = False

    def blocked():
        return (_blocked_owner(cancelled, current_generation, generation) is not None
                or fixture.current_owner() is not fixture.owner
                or (prompted and fixture.authorized(title.copy(), reference) is not True))

    status = recheck(session, blocked, generation)
    if status != 'ready':
        return status, None
    if type(session) is DirectRestart:
        session = session.cloud_reads(generation, blocked)
    elif type(session) is Session:
        session = CloudReads(session, generation, blocked)
    else:
        return 'unavailable', None

    status, checked = check_account(session, blocked)
    if status != 'ready' or checked != generation:
        return (status if status != 'ready' else 'changed'), None

    def approve(metadata, ref, size):
        nonlocal prompted
        answer = confirm(metadata, ref, size)
        prompted = True
        # Do not start another traversal on a grant that now needs refresh.
        return answer if recheck(session, blocked, generation) == 'ready' else None

    group = cloud_choice(identity, generation, reference, session=session, cancelled=blocked, confirm=approve)
    if group is None:
        return 'unavailable', None
    status = recheck(session, blocked, generation)
    if status != 'ready':
        return status, None
    recorder = _Recorder(fixture.player, reference[6:])
    recording = RecordingSession(recorder, generation, blocked, session.current_generation,
                                 playing_file=recorder.playing_file)
    return 'ready', (recording, dict(identity=title, fixture=recorder.key, authorized=True))

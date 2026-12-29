"""One synthetic resume offer from a guarded Video widget. No seek or write."""
from dataclasses import dataclass, replace
from datetime import datetime
from inspect import getattr_static
from types import MethodType

from tools.direct_selection import _title
from tools.native_playback import _playback_interruption
from tools.resume_choice import Activity, _utc, recommend
from tools.resume_prompt import ResumeView
from tools.source_grants import FixtureRecorder
from tools.widget_source import WidgetSource, _READ_FILE


@dataclass(frozen=True, slots=True, repr=False)
class WidgetProgress:
    """Fixture observation for the exact selected file at a fixed UTC horizon.

    A local observation also requires the prior recorder's measured stop.
    Display progress, percentages and a Kodi label cannot supply that evidence.
    Use route None for local, 'direct' or 'cloud' for supplied media and
    existing downloads. The opaque translated fixture alone can coincide.
    """
    account: str
    generation: int
    identity: dict
    fixture: str
    edition: str
    duration: float
    as_of: datetime
    local: Activity | None = None
    trakt: Activity | None = None
    route: str | None = None


def _view(progress, source, selection, previous, as_of, route):
    identity = selection._identity
    if (type(progress) is not WidgetProgress or type(progress.account) is not str
            or type(progress.route) is not type(route) or progress.route != route
            or route is not None and (progress.local is not None or progress.trakt is None)
            or progress.account != source._account or type(progress.generation) is not int
            or progress.generation != source._generation or _title(progress.identity) != identity
            or type(progress.fixture) is not str or progress.fixture != selection._selected._fixture
            or not _utc(progress.as_of) or progress.as_of != as_of):
        return None
    local = progress.local
    choice = recommend(identity, progress.account, progress.generation, progress.edition, progress.duration,
                       as_of=as_of, local=local, trakt=progress.trakt)
    if choice.state == 'unavailable':
        return None
    if local is not None:
        if previous is None or local.completed or previous.stopped_bookmark() != dict(
                identity=identity, generation=progress.generation, fixture=progress.fixture,
                position=local.position, duration=local.duration):
            return None
    return ResumeView(progress.account, progress.fixture, progress.edition, progress.duration,
                      local.at if local else None, progress.trakt, local.edition if local else None)


def resume_local(source, callbacks, *, started_ns, as_of, read, prompt, restart=None, read_trakt=None):
    """Offer R9C after AV start. On restart, read supplies media facts only.

    The first local attempt can recover one measured stop from a private
    checkpoint. Optional read_trakt is a pure local probe of an independent
    verified synthetic snapshot. None means unavailable. Never fetch or
    refresh from this probe, including during the final comparison.
    """
    return _resume(source, callbacks, started_ns, as_of, read, prompt, provider=False,
                   restart=restart, read_trakt=read_trakt)


def resume_provider(source, callbacks, *, started_ns, as_of, read, prompt):
    """Offer only verified Trakt activity for the selected direct or cloud fixture."""
    return _resume(source, callbacks, started_ns, as_of, read, prompt, provider=True)


def _bound(source, account):
    return (type(source._account) is str and type(source._menu._resume_account) is str
            and source._account == source._menu._resume_account == account)


def _resume(source, callbacks, started_ns, as_of, read, prompt, *, provider, restart=None, read_trakt=None):
    stale = ('stale', None)
    if read_trakt is not None and (restart is None or not callable(read_trakt)):
        return stale
    if (type(source) is not WidgetSource or type(source._account) is not str or not _utc(as_of)
            or not callable(read) or not callable(prompt) or not source._lock.acquire(blocking=False)):
        return stale
    try:
        menu = source._menu
        account = source._account
        if provider:
            selection = source.provider_active(callbacks)
            route = 'direct' if callbacks is source.media_callbacks else 'cloud'
            previous = None
            offer = menu.resume_provider
        else:
            if not source.active(callbacks):
                return stale
            selection = menu._local.current
            route = None
            previous = menu._previous_local
            offer = menu.resume_local
        if selection is None or selection._resume_closed:
            return stale
        binding = source._return

        def recorder():
            if not provider:
                return source._local
            return source._media if route == 'direct' else source._sink

        player = recorder()
        session = menu._resume_session(callbacks, provider)
        cloud = source._cloud
        adapter = selection._player
        probe = selection._playing_file
        reader = getattr_static(adapter, '_read_file', None) if route == 'direct' else probe

        def attached():
            # The last saved-row probe can replace only the menu side of
            # the binding. Matching filenames alone cannot transfer a sample.
            if (session is None or source._menu is not menu or recorder() is not player
                    or getattr_static(player, 'getPlayingFile', None) is not _READ_FILE
                    or menu._resume_session(callbacks, provider) is not session
                    or session.current is not selection or selection._player is not adapter
                    or session._player is not adapter or selection._playing_file is not probe
                    or session._playing_file is not probe or type(probe) is not MethodType
                    or probe.__self__ is not adapter):
                return False
            if route == 'cloud':
                return (cloud is not None and menu._cloud_fixture is source._cloud is cloud
                        and cloud.player is player and getattr_static(adapter, '_player', None) is player)
            if type(reader) is not MethodType or reader.__self__ is not player or reader.__func__ is not _READ_FILE:
                return False
            if not provider:
                return session._player is player
            return menu._media_player is player and getattr_static(adapter, '_read_file', None) is reader

        if not attached():
            return stale
        recorded = FixtureRecorder.getPlayingFile(player)
        if type(recorded) is not str or not recorded:
            return stale
        if restart is not None:
            from tools.local_restart import LocalRestart
            if (provider or type(restart) is not LocalRestart or previous is not None
                    or selection._attempt_id != 1 or selection._resume_source is not None):
                return stale
            origin = binding[1]
            episode = origin._item[-1] if origin.identity['kind'] == 'episode' else None
        view = None
        withdrawn = False
        startup = True

        def visible():
            # The last owner probe can withdraw the saved row. Finish with
            # the original local view before exposing progress or a prompt.
            if (source._return is not binding or not binding[1].valid()
                    or _playback_interruption(source._stopped) is not None):
                return False
            item = FixtureRecorder.getPlayingFile(player)
            return (source._return is binding and _bound(source, account)
                    and attached() and type(item) is str
                    and item == recorded
                    and not callbacks.terminal_captured and selection._sequence == callbacks.sequence
                    and (not startup or not selection._resume_closed and selection._sequence == 1))

        def active():
            current = source.provider_active(callbacks) is selection if provider else source.active(callbacks)
            return (current and _bound(source, account)
                    and (restart is None or restart._owns(account, selection._generation)))

        def eligible():
            # The origin guard can capture an event during active(). Poll
            # only local flags after it. Landing requires a later sample.
            return (active() and selection._sequence == callbacks.sequence
                    and (not startup or not selection._resume_closed and selection._sequence == 1))

        def owns_progress():
            return (source._owned() and restart._owns(account, selection._generation)
                    and visible() and _bound(source, account)
                    and restart._owns(account, selection._generation)
                    and source._return is binding and source.local_callbacks is callbacks
                    and menu._local.current is selection and source._local is menu._local._player is player
                    and FixtureRecorder.getPlayingFile(player) == selection._selected._fixture
                    and not callbacks.terminal_captured and selection._sequence == callbacks.sequence
                    and (not startup or selection._sequence == 1 and not selection._resume_closed))

        def compared(media):
            if read_trakt is None:
                return media
            try:
                if not owns_progress():
                    return None
                activity = read_trakt()
                if not owns_progress():
                    return None
                if activity is not None and (type(activity) is not Activity
                                             or activity.at is not None and not _utc(activity.at)):
                    return None
                choice = recommend(selection._identity, account, selection._generation,
                                   media.edition, media.duration, as_of=as_of, trakt=activity)
                return None if choice.state == 'unavailable' else replace(media, trakt=activity)
            except Exception:
                return None

        def fresh():
            nonlocal view
            view = None
            if withdrawn or not eligible() or not visible():
                return None
            progress = read()
            if not eligible():
                return None
            if restart is not None and (type(progress) is not WidgetProgress
                                        or progress.local is not None or progress.trakt is not None):
                return None
            view = _view(progress, source, selection, previous, as_of, route)
            if view is not None and read_trakt is not None:
                view = compared(view)
            return view

        def checkpoint():
            return restart.read(account, selection._generation, dict(selection._identity),
                                view.fixture, view.edition, episode_id=episode)

        def restart_read():
            nonlocal observation
            # Called after each validated view, including the separate
            # landing observation. Never carry the previous offset forward.
            if view is None or withdrawn or not eligible() or not visible():
                return None
            observation = checkpoint()
            return observation if eligible() else None

        def unchanged():
            # A view probe can replace a stop. The independent Trakt
            # observation can also change while the private read waits.
            # Finish with a pure local comparison, never a fetch.
            if observation is None or not owns_progress():
                return False
            revision = restart._revision()
            return (revision is not None and checkpoint() == observation
                    and compared(view) == view and owns_progress()
                    and revision == restart._revision())

        def guarded_prompt(*args):
            # The final view probe may have replaced a local-only stop too.
            if not eligible() or not visible() or (restart is not None and not unchanged()):
                return None
            return prompt(*args)

        observation = None
        if restart is None:
            decision = offer(callbacks, started_ns=started_ns, as_of=as_of, read=fresh, prompt=guarded_prompt)
        else:
            decision = menu._resume(callbacks, started_ns, as_of, fresh, guarded_prompt,
                                    provider=False, restart_read=restart_read)
        startup = False
        # A late veto also retires the one-shot verifier's captured read.
        accepted = decision[0] in ('resume', 'beginning')
        if accepted:
            source._landing_check = callbacks, unchanged if restart is not None else visible
        # Completion suppresses the offer without a prompt, so it still
        # needs a final comparison against any newer measured rewind.
        verify = restart is not None and (accepted or decision[0] == 'completed')
        withdrawn = not active() or not visible() or (verify and not unchanged()) or callbacks.sequence != 1
        return stale if withdrawn else decision
    finally:
        source._lock.release()


def observe_landing(source, callbacks, at_ns):
    """Consume the pending verifier even on access loss. Require a separate sample."""
    if type(source) is not WidgetSource or not source._lock.acquire(blocking=False):
        return False
    try:
        menu = source._menu
        account = menu._resume_account
        check = source._landing_check
        if check is None or check[0] is not callbacks:
            return False
        source._landing_check = None
        if callbacks is source.local_callbacks:
            valid = menu.observe_local_landing(callbacks, at_ns) and source.active(callbacks)
        else:
            valid = menu.observe_provider_landing(callbacks, at_ns) and source.provider_active(callbacks) is not None
        # The final generation probe can withdraw the original saved row.
        return valid and check[1]() and _bound(source, account) and callbacks.sequence == 2
    finally:
        source._lock.release()

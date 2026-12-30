"""Bridge only fabricated, already playable HTTPS sources to a recording player."""
import re
from inspect import getattr_static

from tools.native_playback import _check_fixture
from tools.native_session import RecordingSession
from tools.native_tracks import _same_control


def _fixture_key(url):
    # A one-to-one key in a dedicated recording session. Never consult a local
    # path, normalize a URL, or accept the same basename on a different host.
    if type(url) is not str:
        return None
    match = re.fullmatch(r'https://media\.example/([A-Za-z0-9_-]{1,64}\.(?:mp4|mkv))', url)
    return '/homefx-rehearsal/' + match[1] if match else None


class _MediaRecorder:
    """Use the native session's file guards without widening its local path rules."""

    def __init__(self, player, play, read_file):
        self._player = player
        self._binding = getattr_static(player, 'getPlayingFile', None)
        self._play = play
        self._read_file = read_file

    def _bound(self):
        # Detect replacements without invoking a newly installed descriptor.
        return (getattr_static(self._player, 'getPlayingFile', None) is self._binding
                and _same_control(self._read_file, self._player.getPlayingFile))

    def playing_file(self):
        if not self._bound():
            return None
        value = self._read_file()
        return _fixture_key(value) if self._bound() else None

    def play(self, *, item):
        _check_fixture(item)
        return self._play(item='https://media.example/' + item.removeprefix('/homefx-rehearsal/'))


def media_session(player, generation, cancelled, current_generation):
    play = getattr(player, 'play', None)
    read_file = getattr(player, 'getPlayingFile', None)
    if not callable(play) or not callable(read_file):
        return None
    recorder = _MediaRecorder(player, play, read_file)
    return RecordingSession(recorder, generation, cancelled, current_generation,
                            playing_file=recorder.playing_file)


def play_supplied(session, title, url):
    """Only after the menu validates rights, identity, generation and explicit choice."""
    key = _fixture_key(url)
    if key is None:
        return 'invalid'
    candidate = dict(identity=title, fixture=key, authorized=True)
    return session.choose(title, [candidate], lambda _: 0).value

"""Bind simulated viewer actions to their originating recording selection."""
from tools.native_playback import LocalSelection
from tools.native_resume import ResumeTransfer


class PlaybackControls:
    """Keep this handle with the original UI. Never retarget a delayed action.

    The recording session owns a single player and allocates increasing IDs.
    Subtitle and resume actions share the selection's existing dialog guard.
    """

    def __init__(self, selection, *, previous_dispatch=None):
        if type(selection) is not LocalSelection:
            raise ValueError('invalid_controls_target')
        # The selection owns the one-use link, even if UI code copies the
        # handle. Rebinding it could restore an older stop after a replay.
        with selection._lock:
            if hasattr(selection, '_resume_source'):
                raise ValueError('invalid_controls_target')
            selection._resume_source = previous_dispatch
        self._selection = selection

    def select_subtitle(self, picker, *, requested, preferred=None, guard=None, prepare=None,
                        compact=False, language=None):
        selection = self._selection
        return selection.select_subtitle(picker, attempt_id=selection._attempt_id,
                                         generation=selection._generation, requested=requested,
                                         preferred=preferred, guard=guard, prepare=prepare,
                                         compact=compact, language=language)

    def search_subtitles(self, open_dialog, *, requested):
        selection = self._selection
        return selection.search_subtitles(open_dialog, attempt_id=selection._attempt_id,
                                          generation=selection._generation, requested=requested)

    def resume(self, previous, prompt, seek):
        """Spend one resume decision before any ownership probe or prompt."""
        return ResumeTransfer(previous).offer(self._selection, prompt, seek)

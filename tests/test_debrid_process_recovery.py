"""Interrupt the inactive provider's refresh path with temporary stores and memory sockets."""
from contextlib import closing, contextmanager
from pathlib import Path
import multiprocessing
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from test_debrid_transport import Connections, wire
from resources.lib.debrid_auth import AuthError, Credentials, Tokens
from resources.lib.debrid_session import Session
from resources.lib.debrid_store import CredentialStore, RefreshClaim
from resources.lib.debrid_transport import Transport
from resources.lib.request_limits import RequestLimits


ORIGINAL = Credentials("synthetic-bound", "synthetic-secret")
OLD = Tokens("synthetic-access", "synthetic-refresh", 1050)
ROTATED = Tokens("synthetic-rotated", "synthetic-next", 4600)
EXIT = 23


def refresh_session(profile, checkpoint):
    check = unittest.TestCase()

    def receiving():
        sent = b"".join(network.sockets[0].sent)
        check.assertTrue(sent.startswith(b"POST /oauth/v2/token "))
        check.assertIn(b"code=synthetic-refresh", sent)
        checkpoint("receiving")

    class InterruptedStore(CredentialStore):
        def complete_refresh(self, claim, tokens):
            check.assertEqual(tokens, ROTATED)
            check.assertEqual(len(network.calls), 1)
            checkpoint("before_commit")
            committed = super().complete_refresh(claim, tokens)
            if committed:
                checkpoint("after_commit")
            return committed

    network = Connections([wire(b'{"access_token":"synthetic-rotated","refresh_token":"synthetic-next",'
                                b'"token_type":"Bearer","expires_in":3600}')], tick=receiving)
    limits = RequestLimits(profile, "realdebrid", clock=lambda: 1000)
    transport = Transport(connection_factory=network, rate_limits=limits)
    store = InterruptedStore(profile, clock=lambda: 1000, claim_ttl=10)
    return Session(store, transport.oauth_request, transport.api_request,
                   "synthetic-public", clock=lambda: 1000), network


def crash():
    """Exit without running the session's error handlers or any cleanup."""
    profile, boundary = sys.argv[1:]

    def checkpoint(stage):
        if stage == boundary:
            os._exit(EXIT)

    session, _ = refresh_session(profile, checkpoint)
    session.account()
    raise AssertionError("Expected an abrupt process exit")


def delayed_refresh(profile, boundary, paused, resume):
    check = unittest.TestCase()

    def checkpoint(stage):
        if stage == boundary:
            paused.set()
            check.assertTrue(resume.wait(15), "Parent did not release refresh")

    session, network = refresh_session(profile, checkpoint)
    reason = "cancelled" if boundary == "receiving" else "session_changed"
    with check.assertRaisesRegex(AuthError, "^" + reason + "$"):
        session.account()
    # No retry or account GET under either the old or replacement grant.
    check.assertEqual(len(network.calls), 1)


class DebridProcessRecoveryTests(unittest.TestCase):
    def interrupt(self, boundary):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.profile = Path(directory.name)
        self.now = 1000
        self.assertTrue(self.reopen().install(ORIGINAL, OLD))
        RequestLimits(self.profile, "trakt", clock=lambda: self.now).observe(429, {"retry-after": "35"})
        child = subprocess.run(
            [sys.executable, "-c", "from test_debrid_process_recovery import crash; crash()",
             directory.name, boundary], cwd=Path(__file__).resolve().parent,
            capture_output=True, timeout=15, check=False)
        self.assertEqual(child.returncode, EXIT)
        self.assertEqual((child.stdout, child.stderr), (b"", b""))
        # A killed process still consumed its provider request, while the other
        # provider's cooldown in the very same profile must remain independent.
        with closing(sqlite3.connect(self.profile / "limits/requests.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT provider, stamp FROM issued").fetchall(),
                             [("realdebrid", 1000)])
        self.assertEqual(RequestLimits(self.profile, "trakt", clock=lambda: self.now).reserve(), 35)

    def reopen(self):
        return CredentialStore(self.profile, clock=lambda: self.now, claim_ttl=10)

    def session(self, network):
        transport = Transport(connection_factory=network, rate_limits=RequestLimits(
            self.profile, "realdebrid", clock=lambda: self.now))
        return Session(self.reopen(), transport.oauth_request, transport.api_request,
                       "synthetic-public", clock=lambda: self.now)

    def assert_account_read(self, access):
        network = Connections([wire(b'{"type":"premium","premium":3600,"expiration":"2030-01-01T00:00:00Z"}')])
        self.session(network).account()
        self.assertEqual(len(network.calls), 1)
        sent = b"".join(network.sockets[0].sent)
        self.assertTrue(sent.startswith(b"GET /rest/1.0/user "))
        self.assertIn(b"Bearer " + access.encode("ascii"), sent)

    @contextmanager
    def paused_refresh(self, boundary):
        context = multiprocessing.get_context("spawn")
        paused, resume = context.Event(), context.Event()
        worker = context.Process(target=delayed_refresh, args=(self.profile, boundary, paused, resume))
        worker.start()
        try:
            self.assertTrue(paused.wait(15), "Child did not reach refresh boundary")
            yield
            resume.set()
            worker.join(15)
            self.assertEqual(worker.exitcode, 0)
        finally:
            resume.set()
            if worker.is_alive():
                worker.kill()
                worker.join(5)
            worker.close()

    def test_concurrent_process_cannot_replay_or_restore_superseded_refresh(self):
        for boundary in ("receiving", "before_commit"):
            self.check_superseded_refresh(boundary, generation=1)

    def test_account_change_after_refresh_commit_blocks_original_process_read(self):
        # The new grant is durable, but the original account GET has not started.
        self.check_superseded_refresh("after_commit", generation=2)

    def check_superseded_refresh(self, boundary, generation):
        self.now = 1000
        replacement = Credentials("synthetic-other", "synthetic-other-secret")
        fresh = Tokens("synthetic-fresh", "synthetic-fresh-refresh", 5000)
        for action in ("replace", "disconnect"):
            with self.subTest(boundary=boundary, action=action), tempfile.TemporaryDirectory() as directory:
                self.profile = Path(directory)
                self.assertTrue(self.reopen().install(ORIGINAL, OLD))
                network = Connections([])
                with self.paused_refresh(boundary):
                    snapshot = self.reopen().snapshot()
                    self.assertEqual(snapshot.generation, generation)
                    reader = self.session(network)
                    if boundary == "after_commit":
                        self.assertEqual(snapshot.state, "ready")
                        self.assertEqual((snapshot.credentials, snapshot.tokens), (ORIGINAL, ROTATED))
                        self.assertFalse(reader.disconnect(expected_generation=1))
                    else:
                        self.assertEqual(snapshot.state, "refreshing")
                        self.assertIsNone(snapshot.credentials)
                        self.assertIsNone(snapshot.tokens)
                        with self.assertRaisesRegex(AuthError, "^refresh_busy$"):
                            reader.account()
                    if action == "replace":
                        self.assertTrue(self.reopen().install(replacement, fresh, expected_generation=generation))
                    else:
                        self.assertTrue(reader.disconnect(expected_generation=generation))

                current = self.reopen().snapshot()
                self.assertEqual(current.generation, generation + 1)
                if action == "replace":
                    self.assertEqual(current.state, "ready")
                    self.assertEqual((current.credentials, current.tokens), (replacement, fresh))
                    self.assert_account_read(fresh.access_token)
                else:
                    self.assertEqual(current.state, "disconnected")
                    self.assertIsNone(current.credentials)
                    self.assertIsNone(current.tokens)
                    with self.assertRaisesRegex(AuthError, "^reauthentication_required$"):
                        self.session(network).account()
                self.assertFalse(network.calls)

    def test_abandoned_claim_blocks_replay_and_late_completion_after_new_login(self):
        for boundary in ("receiving", "before_commit"):
            with self.subTest(boundary=boundary):
                self.interrupt(boundary)
                # Reconstruct a late writer with the actual claim owner and the
                # original synthetic material. No claim secrets should be on disk.
                with closing(sqlite3.connect(self.profile / "realdebrid/credentials.sqlite3")) as db:
                    owner, *material = db.execute(
                        "SELECT owner, client_id, client_secret, access, refresh FROM credential").fetchone()
                self.assertEqual(material, [None] * 4)
                stale = RefreshClaim(owner, 1, ORIGINAL, OLD)
                network = Connections([])
                for when, state, reason in ((1000, "refreshing", "refresh_busy"),
                                            (1009, "refreshing", "refresh_busy"),
                                            (1010, "reauth", "reauthentication_required")):
                    self.now = when
                    snapshot = self.reopen().snapshot()
                    self.assertEqual((snapshot.state, snapshot.generation), (state, 1))
                    self.assertIsNone(snapshot.tokens)
                    self.assertIsNone(snapshot.credentials)
                    self.assertIsNone(self.reopen().claim_refresh(1))
                    with self.assertRaisesRegex(AuthError, "^" + reason + "$"):
                        self.session(network).account()
                self.assertFalse(network.calls)
                store = self.reopen()
                self.assertFalse(store.complete_refresh(stale, ROTATED))
                self.assertTrue(store.disconnect(expected_generation=1))
                new = Credentials("synthetic-other", "synthetic-other-secret")
                tokens = Tokens("synthetic-fresh", "synthetic-fresh-refresh", 5000)
                self.assertTrue(store.install(new, tokens, expected_generation=2))
                self.assertFalse(store.complete_refresh(stale, ROTATED))
                self.assertFalse(store.fail_refresh(stale))
                current = self.reopen().snapshot()
                self.assertEqual((current.credentials, current.tokens, current.generation), (new, tokens, 3))
                self.assert_account_read(tokens.access_token)

    def test_exit_after_commit_reopens_rotated_grant_without_second_exchange(self):
        self.interrupt("after_commit")
        self.now = 1010
        current = self.reopen().snapshot()
        self.assertEqual((current.state, current.generation), ("ready", 2))
        self.assertEqual((current.credentials, current.tokens), (ORIGINAL, ROTATED))
        self.assert_account_read(ROTATED.access_token)

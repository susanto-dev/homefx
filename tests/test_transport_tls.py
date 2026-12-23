"""Exercise both read-only HTTPS clients over local TLS socket pairs."""
from contextlib import ExitStack
from pathlib import Path
import ssl
import sys
import unittest

from tls_fixture import TLSFixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addons/plugin.video.homefx"))
from resources.lib import debrid_transport, trakt_transport


AUTH = {"Authorization": "Bearer synthetic-access"}
SERVICES = (
    (trakt_transport, "api.trakt.tv", "/users/settings",
     {**AUTH, "trakt-api-key": "synthetic-client", "trakt-api-version": "2",
      "Content-Type": "application/json"}),
    (debrid_transport, "api.real-debrid.com", "/rest/1.0/user", AUTH),
)
RESPONSE = (b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
            b'Content-Length: 11\r\nConnection: close\r\n\r\n{"ok":true}')


class TransportTLSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        cls.tls = stack.enter_context(TLSFixture())

    def assert_connection(self, peer, host, hostname):
        # The factory maps the fixed API destination to a reserved test name.
        self.assertEqual(peer.calls, [host])
        self.assertEqual(peer.sni, hostname)
        self.assertEqual(len(peer.contexts), 1)
        self.assertTrue(peer.contexts[0].check_hostname)
        self.assertEqual(peer.contexts[0].verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(peer.closed)

    def test_verified_peer_receives_one_authenticated_get(self):
        for module, host, path, headers in SERVICES:
            with self.subTest(host=host):
                with self.tls.exchange(RESPONSE) as peer:
                    transport = module.Transport(connection_factory=peer.connect)
                    response = transport.api_request("GET", path, headers)
                self.assert_connection(peer, host, "service.invalid")
                self.assertFalse(peer.refused)
                self.assertIsNone(peer.error)
                self.assertEqual((response.status, response.body), (200, {"ok": True}))
                head, body = peer.request.split(b"\r\n\r\n", 1)
                lines = head.split(b"\r\n")
                self.assertEqual(lines[0], f"GET {path} HTTP/1.1".encode("ascii"))
                self.assertIn(b"Host: service.invalid", lines)
                self.assertEqual(lines.count(b"Authorization: Bearer synthetic-access"), 1)
                self.assertEqual(body, b"")

    def assert_refused(self, trusted, hostname, verify_code):
        for module, host, path, headers in SERVICES:
            with self.subTest(host=host):
                with self.tls.exchange(RESPONSE, trusted=trusted, hostname=hostname) as peer:
                    transport = module.Transport(connection_factory=peer.connect)
                    with self.assertRaises(module.TransportError) as caught:
                        transport.api_request("GET", path, headers)
                self.assert_connection(peer, host, hostname)
                self.assertTrue(peer.refused)
                self.assertIsInstance(peer.error, ssl.SSLCertVerificationError)
                self.assertEqual(peer.error.verify_code, verify_code)
                self.assertEqual(peer.request, b"")
                self.assertEqual(caught.exception.args, ("transport_failed",))
                self.assertIsNone(caught.exception.__cause__)
                self.assertTrue(caught.exception.__suppress_context__)

    def test_untrusted_certificate_blocks_http(self):
        # OpenSSL X509_V_ERR_DEPTH_ZERO_SELF_SIGNED_CERT
        self.assert_refused(trusted=False, hostname="service.invalid", verify_code=18)

    def test_trusted_certificate_for_wrong_hostname_blocks_http(self):
        # OpenSSL X509_V_ERR_HOSTNAME_MISMATCH
        self.assert_refused(trusted=True, hostname="wrong.invalid", verify_code=62)

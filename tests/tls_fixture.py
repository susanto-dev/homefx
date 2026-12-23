"""One synthetic HTTPS GET per Unix socket pair, with native TLS verification."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import http.client
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
from unittest.mock import patch


class TLSFixture:
    def __enter__(self):
        self.server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        with tempfile.TemporaryDirectory() as directory:
            key = Path(directory, 'key.pem')
            cert = Path(directory, 'cert.pem')
            subprocess.run([
                'openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                '-subj', '/CN=service.invalid', '-addext', 'subjectAltName=DNS:service.invalid',
                '-addext', 'basicConstraints=critical,CA:FALSE', '-keyout', key, '-out', cert,
            ], check=True, capture_output=True, timeout=15)
            self.server.load_cert_chain(cert, key)
            self.certificate = cert.read_text(encoding='ascii')
        return self

    def __exit__(self, *exc):
        self.server = None

    @contextmanager
    def exchange(self, response, *, trusted=True, hostname='service.invalid'):
        reader, writer = socket.socketpair(socket.AF_UNIX)
        with reader, writer, ThreadPoolExecutor(max_workers=1) as pool:
            writer.settimeout(3)
            peer = _Peer(reader, self.certificate if trusted else None, hostname)
            self.server.sni_callback = peer.record_name
            future = pool.submit(peer.serve, self.server, writer, response)
            try:
                with patch('socket.getaddrinfo', side_effect=AssertionError('DNS forbidden')) as dns, \
                        patch('socket.create_connection', side_effect=AssertionError('TCP forbidden')) as tcp:
                    yield peer
                    dns.assert_not_called()
                    tcp.assert_not_called()
            finally:
                peer.closed = peer.client.fileno() == -1
                peer.client.close()
                future.result(timeout=5)
                self.server.sni_callback = None


class _Peer:
    def __init__(self, client, certificate, hostname):
        self.client = client
        self.certificate = certificate
        self.hostname = hostname
        self.calls = []
        self.contexts = []
        self.sni = self.error = None
        self.refused = self.closed = False
        self.request = b''

    def record_name(self, sock, name, context):
        self.sni = name

    def serve(self, context, writer, response):
        try:
            secure = context.wrap_socket(writer, server_side=True)
        except ssl.SSLError:
            self.refused = True
            return
        with secure:
            while b'\r\n\r\n' not in self.request:
                chunk = secure.recv(4096)
                if not chunk or len(self.request) + len(chunk) > 16384:
                    raise AssertionError('Missing or oversized synthetic GET headers')
                self.request += chunk
            secure.sendall(response)

    def connect(self, host, *, port, timeout, context):
        if port != 443:
            raise AssertionError('Expected HTTPS port')
        self.calls.append(host)
        self.contexts.append(context)
        if self.certificate:
            context.load_verify_locations(cadata=self.certificate)
        peer = self

        def attach(connection):
            peer.client.settimeout(min(3, connection.timeout))
            connection.sock = peer.client

        class Connection(http.client.HTTPSConnection):
            def connect(self):
                # Replace only TCP setup. HTTPSConnection still performs the handshake.
                with patch.object(http.client.HTTPConnection, 'connect', attach):
                    try:
                        super().connect()
                    except ssl.SSLCertVerificationError as error:
                        peer.error = error
                        raise
                    peer.client = self.sock

        return Connection(self.hostname, port=port, timeout=timeout, context=context)

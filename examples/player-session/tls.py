"""A TLS 1.3 connection with OpenSSL's key exporter, for the example. Python's own ssl module has no exporter, so this calls libssl; the
functions named here are the ones a game in C or C++ calls."""
from __future__ import annotations

import ctypes
import select
import socket
import time

from tgos.session import EXPORTER_LABEL, SIZE

_ssl, _crypto = ctypes.CDLL("libssl.so.3"), ctypes.CDLL("libcrypto.so.3")
_P, _I, _S, _L = ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_long
for _name, _result, _arguments in (
        ("TLS_client_method", _P, []), ("TLS_server_method", _P, []), ("SSL_CTX_new", _P, [_P]), ("SSL_CTX_free", None, [_P]),
        ("SSL_CTX_ctrl", _L, [_P, _I, _L, _P]), ("SSL_CTX_set_num_tickets", _I, [_P, ctypes.c_size_t]),
        ("SSL_CTX_use_certificate_chain_file", _I, [_P, _S]), ("SSL_CTX_use_PrivateKey_file", _I, [_P, _S, _I]),
        ("SSL_CTX_load_verify_locations", _I, [_P, _S, _S]), ("SSL_CTX_set_verify", None, [_P, _I, _P]),
        ("SSL_new", _P, [_P]), ("SSL_free", None, [_P]), ("SSL_set_fd", _I, [_P, _I]), ("SSL_set1_host", _I, [_P, _S]),
        ("SSL_accept", _I, [_P]), ("SSL_connect", _I, [_P]), ("SSL_read", _I, [_P, _P, _I]), ("SSL_write", _I, [_P, _P, _I]),
        ("SSL_get_error", _I, [_P, _I]), ("SSL_shutdown", _I, [_P]),
        ("SSL_export_keying_material", _I, [_P, _P, ctypes.c_size_t, _S, ctypes.c_size_t, _S, ctypes.c_size_t, _I])):
    _function = getattr(_ssl, _name)
    _function.restype, _function.argtypes = _result, _arguments
_crypto.ERR_get_error.restype = ctypes.c_ulong
_crypto.ERR_reason_error_string.restype, _crypto.ERR_reason_error_string.argtypes = _S, [ctypes.c_ulong]

SET_MIN_PROTO_VERSION, TLS1_3, FILETYPE_PEM, VERIFY_PEER = 123, 0x0304, 1, 1      # openssl/ssl.h, openssl/tls1.h
WANT_READ, WANT_WRITE, ZERO_RETURN = 2, 3, 6
MAX_LINE = 1024 * 1024          # a signed result has some 30 KB
PATIENCE = 10.0                 # seconds for the handshake and for a write


class Connection:
    """One end of a TLS 1.3 connection that carries lines. The server's end has a certificate and its key, the player's end a file of
    certificates to trust and the server's name. To be used by one thread."""

    def __init__(self, sock: socket.socket, certificate: str = "", key: str = "", trust: str = "", host: str = ""):
        sock.setblocking(False)
        self._sock, self._buffer, self._tls = sock, b"", None
        context = _ssl.SSL_CTX_new(_ssl.TLS_server_method() if certificate else _ssl.TLS_client_method())
        try:
            self._must(_ssl.SSL_CTX_ctrl(context, SET_MIN_PROTO_VERSION, TLS1_3, None))
            if certificate:
                self._must(_ssl.SSL_CTX_use_certificate_chain_file(context, certificate.encode()))
                self._must(_ssl.SSL_CTX_use_PrivateKey_file(context, key.encode(), FILETYPE_PEM))
                self._must(_ssl.SSL_CTX_set_num_tickets(context, 0))    # no resumption: every connection is new and proves itself
            else:
                self._must(_ssl.SSL_CTX_load_verify_locations(context, trust.encode(), None))
                _ssl.SSL_CTX_set_verify(context, VERIFY_PEER, None)
            self._tls = _ssl.SSL_new(context)
        finally:
            _ssl.SSL_CTX_free(context)
        try:
            self._must(_ssl.SSL_set_fd(self._tls, sock.fileno()))
            if not certificate:
                self._must(_ssl.SSL_set1_host(self._tls, host.encode()))
            self._do(_ssl.SSL_accept if certificate else _ssl.SSL_connect)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _must(result: int) -> None:
        if result <= 0:
            raise ConnectionError(Connection._reason())

    @staticmethod
    def _reason() -> str:
        reason = _crypto.ERR_reason_error_string(_crypto.ERR_get_error())
        _crypto.ERR_clear_error()
        return "TLS: " + (reason.decode() if reason else "the connection broke off")

    def _do(self, call, *arguments, patience: float = PATIENCE) -> int:
        end = time.monotonic() + patience
        while True:
            _crypto.ERR_clear_error()
            n = call(self._tls, *arguments)
            if n > 0:
                return n
            why = _ssl.SSL_get_error(self._tls, n)
            if why == ZERO_RETURN:
                raise ConnectionError("the other end closed the connection")
            if why not in (WANT_READ, WANT_WRITE):
                raise ConnectionError(self._reason())
            ready = select.poll()               # select.select() takes no socket whose number is over 1023
            ready.register(self._sock, select.POLLIN if why == WANT_READ else select.POLLOUT)
            if not ready.poll(1000 * max(0.0, end - time.monotonic())):
                raise TimeoutError(f"the other end was silent for {patience:.0f} s")

    def export(self, nonce: bytes) -> bytes:
        """TLS-Exporter(EXPORTER_LABEL, nonce, 32) of this connection: the same at both ends, and at no end of any other connection."""
        out, label = ctypes.create_string_buffer(SIZE), EXPORTER_LABEL.encode()
        self._must(_ssl.SSL_export_keying_material(self._tls, out, SIZE, label, len(label), nonce, len(nonce), 1))
        return out.raw

    def send(self, line: str) -> None:
        data = line.encode() + b"\n"
        while data:
            data = data[self._do(_ssl.SSL_write, data, len(data)):]

    def receive(self, patience: float) -> bytes | None:
        """The next line, or None when it was not whole within `patience` seconds. ConnectionError when the connection has ended."""
        part, end = ctypes.create_string_buffer(16384), time.monotonic() + patience
        while b"\n" not in self._buffer:
            if len(self._buffer) > MAX_LINE:
                raise ConnectionError("a line is too long")
            try:
                n = self._do(_ssl.SSL_read, part, len(part), patience=end - time.monotonic())      # in all: somebody may send a line byte by byte
            except TimeoutError:
                return None
            self._buffer += part.raw[:n]
        line, self._buffer = self._buffer.split(b"\n", 1)
        return line

    def close(self) -> None:
        if self._tls:
            _ssl.SSL_shutdown(self._tls)        # says goodbye and does not wait for the answer
            _ssl.SSL_free(self._tls)
            self._tls = None
        self._sock.close()

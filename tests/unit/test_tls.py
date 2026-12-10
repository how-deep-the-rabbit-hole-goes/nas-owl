"""HTTPS: echte TLS-Verbindungen gegen einen lokalen aiohttp-Server mit einer im Test erzeugten CA.

Die Verbindungstests brauchen `cryptography` (kommt mit Home Assistant); ohne das Paket werden sie uebersprungen.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import ssl

import aiohttp
import pytest
from aiohttp import web
from core_loader import api, const, load_expected


@pytest.fixture(scope="module")
def pki(tmp_path_factory):
    pytest.importorskip("cryptography")
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    now = dt.datetime.now(dt.UTC)

    def name(cn):
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])

    def base(subject, issuer, public_key):
        return (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(public_key)
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1))
            .not_valid_after(now + dt.timedelta(days=30))
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(public_key), critical=False)
        )

    ca_key = ec.generate_private_key(ec.SECP256R1())
    usage = {k: False for k in ("content_commitment", "key_encipherment", "data_encipherment", "key_agreement",
                                "encipher_only", "decipher_only")}
    ca = (
        base(name("NAS Owl Test CA"), name("NAS Owl Test CA"), ca_key.public_key())
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, **usage), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    key = ec.generate_private_key(ec.SECP256R1())
    cert = (
        base(name("nas.test"), ca.subject, key.public_key())
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("nas.test")]), critical=False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    pem = serialization.Encoding.PEM
    folder = tmp_path_factory.mktemp("pki")
    (folder / "cert.pem").write_bytes(cert.public_bytes(pem) + ca.public_bytes(pem))
    (folder / "key.pem").write_bytes(
        key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    server = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    server.load_cert_chain(folder / "cert.pem", folder / "key.pem")
    return {
        "server": server,
        "ca": ca.public_bytes(pem).decode(),
        "fingerprint": hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest(),
    }


async def _serve_tls(server_ctx, coro):
    async def handler(request):
        return web.json_response(load_expected("01-healthy"))

    app = web.Application()
    app.router.add_route("GET", "/{tail:.*}", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=server_ctx)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    try:
        async with aiohttp.ClientSession() as session:
            return await coro(session, port)
    finally:
        await runner.cleanup()


def fetch(pki, tls):
    async def go(session, port):
        return await api.fetch_status(session, "127.0.0.1", port, tls=tls)

    return asyncio.run(_serve_tls(pki["server"], go))


def read_cert(pki, ca=None):
    async def go(session, port):
        return await asyncio.get_running_loop().run_in_executor(None, api.read_certificate, "127.0.0.1", port, ca)

    return asyncio.run(_serve_tls(pki["server"], go))


def test_own_ca_with_matching_name(pki):
    data = fetch(pki, api.Tls(const.TLS_CA, name="nas.test", ca=pki["ca"]))
    assert data["schema"] == 1


def test_own_ca_with_other_name_fails(pki):
    with pytest.raises(api.CertificateError):
        fetch(pki, api.Tls(const.TLS_CA, name="other.test", ca=pki["ca"]))


def test_pinned_fingerprint(pki):
    assert fetch(pki, api.Tls(const.TLS_FINGERPRINT, fingerprint=pki["fingerprint"]))["schema"] == 1
    with pytest.raises(api.CertificateError):
        fetch(pki, api.Tls(const.TLS_FINGERPRINT, fingerprint="00" * 32))


def test_public_mode_rejects_a_private_ca(pki):
    with pytest.raises(api.CertificateError):
        fetch(pki, api.Tls(const.TLS_PUBLIC, name="nas.test"))


def test_read_certificate(pki):
    untrusted = read_cert(pki)
    assert untrusted.trusted is False and untrusted.fingerprint == pki["fingerprint"] and untrusted.name is None
    trusted = read_cert(pki, pki["ca"])
    assert trusted.trusted is True and trusted.name == "nas.test" and "NAS Owl Test CA" in trusted.issuer
    assert trusted.not_after
    with pytest.raises(api.InvalidCa):
        read_cert(pki, "kein Zertifikat")


def test_read_certificate_without_server():
    with pytest.raises(api.CannotConnect):
        api.read_certificate("127.0.0.1", 9, timeout=2)


def test_tls_settings_round_trip_and_errors():
    tls = api.Tls(const.TLS_CA, name="nas.test", ca="PEM")
    assert api.Tls.from_data({"host": "x", **tls.as_data()}) == tls
    with pytest.raises(api.InvalidCa):
        api.Tls(const.TLS_CA, name="nas.test", ca="kein Zertifikat").ssl()
    assert isinstance(api.Tls(const.TLS_FINGERPRINT, fingerprint="ab" * 32).ssl(), aiohttp.Fingerprint)
    public = api.Tls(const.TLS_PUBLIC, name="nas.test").ssl()
    assert isinstance(public, ssl.SSLContext) and public.check_hostname and public.verify_mode == ssl.CERT_REQUIRED


def test_https_url_and_fingerprint_format():
    assert api.build_url("192.168.1.20", 8543, https=True) == "https://192.168.1.20:8543/nas_owl/status.json"
    assert api.build_url("nas.local", 443, https=True) == "https://nas.local/nas_owl/status.json"
    assert api.format_fingerprint("ab01" * 2) == "AB:01:AB:01"

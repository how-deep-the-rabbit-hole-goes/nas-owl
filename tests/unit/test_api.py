"""Abruf von status.json gegen einen echten kleinen HTTP-Server (aiohttp, nur lokal).

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import asyncio
import json

import aiohttp
import pytest
from aiohttp import web
from core_loader import api, load_expected


async def _serve(handler, coro):
    app = web.Application()
    app.router.add_route("GET", "/{tail:.*}", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    try:
        async with aiohttp.ClientSession() as session:
            return await coro(session, port)
    finally:
        await runner.cleanup()


def run(handler, **kwargs):
    async def go(session, port):
        return await api.fetch_status(session, "127.0.0.1", port, **kwargs)

    return asyncio.run(_serve(handler, go))


def test_ok_returns_raw_json_and_uses_path():
    seen = {}

    async def handler(request):
        seen["path"] = request.path
        return web.json_response(load_expected("01-healthy"))

    data = run(handler)
    assert data["schema"] == 1 and data["arrays"][0]["name"] == "md1"
    assert seen["path"] == "/nas_owl/status.json"


@pytest.mark.parametrize("status", [404, 403, 302])
def test_app_missing(status):
    async def handler(request):
        if status == 302:
            raise web.HTTPFound("/")
        return web.Response(status=status, text="no")

    with pytest.raises(api.AppNotFound):
        run(handler)


def test_server_error_is_cannot_connect():
    async def handler(request):
        return web.Response(status=500)

    with pytest.raises(api.CannotConnect):
        run(handler)


def test_html_page_is_invalid_response():
    # z. B. My Cloud Home oder eine Login-Seite: kein NAS Owl
    async def handler(request):
        return web.Response(text="<html><body>My Cloud</body></html>", content_type="text/html")

    with pytest.raises(api.InvalidResponse):
        run(handler)


def test_oversized_body_is_rejected():
    async def handler(request):
        return web.Response(body=b"{" + b" " * (api.MAX_RESPONSE_BYTES + 10) + b"}", content_type="application/json")

    with pytest.raises(api.InvalidResponse):
        run(handler)


def _in_two_parts(body, with_length):
    async def handler(request):
        resp = web.StreamResponse(headers={"Content-Type": "application/json"})
        if with_length:
            resp.content_length = len(body)
        await resp.prepare(request)
        await resp.write(body[: len(body) // 2])
        await asyncio.sleep(0.05)
        await resp.write(body[len(body) // 2 :])
        await resp.write_eof()
        return resp

    return handler


@pytest.mark.parametrize("with_length", [True, False])
def test_body_arriving_in_parts_is_read_completely(with_length):
    # ueber HTTPS kommt status.json oft in mehreren TLS-Records an
    body = json.dumps(load_expected("01-healthy")).encode()
    assert run(_in_two_parts(body, with_length))["schema"] == 1


def test_oversized_body_without_length_is_rejected():
    with pytest.raises(api.InvalidResponse):
        run(_in_two_parts(b"{" + b" " * (api.MAX_RESPONSE_BYTES + 10) + b"}", False))


def test_newer_schema_is_unsupported():
    async def handler(request):
        return web.json_response({"schema": 2, "arrays": []})

    with pytest.raises(api.UnsupportedSchema) as err:
        run(handler)
    assert err.value.schema == 2


@pytest.mark.parametrize("payload", [[], {"arrays": []}, {"schema": "1"}, {"schema": 0}])
def test_wrong_shape(payload):
    async def handler(request):
        return web.Response(text=json.dumps(payload), content_type="application/json")

    with pytest.raises(api.InvalidResponse):
        run(handler)


def test_timeout_is_cannot_connect():
    async def handler(request):
        await asyncio.sleep(2)
        return web.json_response({"schema": 1})

    with pytest.raises(api.CannotConnect):
        run(handler, timeout=0.3)


def test_connection_refused_is_cannot_connect():
    async def go():
        async with aiohttp.ClientSession() as session:
            await api.fetch_status(session, "127.0.0.1", 1, timeout=2)

    with pytest.raises(api.CannotConnect):
        asyncio.run(go())


@pytest.mark.parametrize(
    "host", ["192.168.1.20", " nas.local ", "MyCloudEX2Ultra", "my_nas.example.org.", "fe80::1", "2001:db8::20"]
)
def test_valid_host_accepts_names_and_addresses(host):
    assert api.valid_host(host)


@pytest.mark.parametrize(
    "host",
    ["", "http://nas", "nas/x", "nas:80", "user@nas", "nas?a=1", "nas#x", "a b", "-nas", "nas-", "x" * 64, "a..", "a" * 254],
)
def test_valid_host_rejects_urls_and_junk(host):
    assert not api.valid_host(host)


def test_build_url():
    assert api.build_url("192.168.1.20", 80) == "http://192.168.1.20/nas_owl/status.json"
    assert api.build_url(" nas.local ", 8080) == "http://nas.local:8080/nas_owl/status.json"
    assert api.build_url("fe80::1", 80) == "http://[fe80::1]/nas_owl/status.json"

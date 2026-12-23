"""1223: catalogue and forwarding checks for paging/snapshot bridge params.

Pure in-process fake connector over a real WebSocket on an OS-assigned port
(never 61190, never a real editor or daemon). What is pinned:

1. ``ACTIONS`` lists the new optional parameters after the legacy ones for
   ``sys.get_document_source``, ``sch.readback`` and ``pcb.readback``, with
   ``risk="read"`` and ``params_schema``/``returns`` describing them; ``nets``
   is listed on ``pcb.readback`` only and its refusal on a schematic read is
   documented.
2. A CLI request carrying those params reaches the connector byte-for-byte
   unchanged and the connector's paged/hashed answer comes back intact.
"""

import asyncio
import json

import websockets

from boardwise.bridge.daemon import BridgeDaemon, _bound_port, start_server
from boardwise.bridge.protocol import (
    ACTIONS,
    PROTOCOL_VERSION,
    decode_frame,
    frame_kind,
    request_frame,
    response_frame,
)

TOKEN = "test-token-page-snap-1223"
PAIR_CODE = "ABCD-EFGH"
BY_NAME = {action.name: action for action in ACTIONS}


def test_actions_catalogue_declares_the_new_optional_params():
    sys_action = BY_NAME["sys.get_document_source"]
    assert sys_action.risk == "read"
    assert sys_action.params == ("maxChars", "uuid", "offset", "withHash")
    assert "offset" in sys_action.params_schema
    assert "withHash" in sys_action.params_schema
    assert "BAD_REQUEST" in sys_action.params_schema
    assert "offset" in sys_action.returns
    assert "nextOffset" in sys_action.returns
    assert "totalChars" in sys_action.returns
    assert "sourceSha256" in sys_action.returns
    assert "UTF-8" in sys_action.returns

    sch = BY_NAME["sch.readback"]
    assert sch.risk == "read"
    assert sch.params == ("includePrimitives", "refs", "offset", "limit", "withHash", "uuid")
    assert "nets" not in sch.params
    assert "nets" in sch.params_schema
    assert "BAD_REQUEST" in sch.params_schema
    assert "snapshotHash" in sch.params_schema
    assert "totalComponents" in sch.returns
    assert "snapshotHash" in sch.returns
    assert "designator" in sch.returns

    pcb = BY_NAME["pcb.readback"]
    assert pcb.risk == "read"
    assert pcb.params == (
        "includePrimitives", "refs", "nets", "offset", "limit", "withHash", "uuid",
    )
    assert "nets" in pcb.params_schema
    assert "includePrimitives" in pcb.params_schema
    assert "fields.Net" in pcb.returns
    assert "snapshotHash" in pcb.returns
    assert "__meta" in pcb.returns


async def _next_frame(ws):
    while True:
        frame = decode_frame(await ws.recv())
        if frame_kind(frame) != "event":
            return frame


async def _hello(port, role, **extra):
    ws = await websockets.connect(f"ws://127.0.0.1:{port}", max_size=None)
    banner = decode_frame(await ws.recv())
    assert frame_kind(banner) == "event"
    params = {
        "token": TOKEN, "role": role, "protocol": PROTOCOL_VERSION, "client": "fake-1223",
        **extra,
    }
    if role == "connector":
        params["pairCode"] = PAIR_CODE
    await ws.send(request_frame("hello", params, id="hello"))
    return ws, await _next_frame(ws)


def _connector_answer(action, params):
    if action == "sys.get_document_source":
        if "offset" in params or params.get("withHash") is True:
            return {
                "source": "sys_FileManager.getDocumentSource",
                "uuid": "page-1", "name": "P1", "type": "page",
                "chars": 4_200_000, "maxChars": params.get("maxChars", 65536),
                "offset": params.get("offset", 0), "truncated": True,
                "data": "window", "headLines": 0, "totalChars": 4_200_000,
                "nextOffset": params.get("offset", 0) + 6,
                **({"sourceSha256": "a" * 64} if params.get("withHash") is True else {}),
                "note": "paged",
            }
        return {
            "source": "sys_FileManager.getDocumentSource",
            "uuid": "page-1", "name": "P1", "type": "page",
            "chars": 9, "maxChars": 65536, "truncated": False,
            "data": "012345678", "headLines": 0,
        }
    if action in ("sch.readback", "pcb.readback"):
        enhanced = any(
            key in params for key in ("refs", "nets", "offset", "limit")
        ) or params.get("withHash") is True
        base = {
            "kind": "pcb" if action == "pcb.readback" else "sch",
            "components": [{"primitiveId": "c1", "designator": "U1"}],
            "primitives": [],
            "componentCount": 1,
        }
        if enhanced:
            base.update({
                "totalComponents": 3, "offset": params.get("offset", 0),
                "nextOffset": None, "snapshotHash": "b" * 64,
            })
        return base
    return {}


async def _scenario(tmp_path):
    daemon = BridgeDaemon(token=TOKEN, home=tmp_path, write_projects={"*"})
    daemon._local_action("pair.authorize", role="cli", params={"code": PAIR_CODE})
    server = await start_server(daemon, "127.0.0.1", 0)
    port = _bound_port(server)
    async with server:
        conn, conn_reply = await _hello(
            port, "connector", connectorVersion="0.6.4", instanceId="w-1223",
        )
        assert conn_reply["ok"] is True, conn_reply
        cli, cli_reply = await _hello(port, "cli")
        assert cli_reply["ok"] is True, cli_reply

        async def roundtrip(action, params, request_id):
            await cli.send(request_frame(action, params, id=request_id))
            forwarded = await _next_frame(conn)
            assert forwarded["action"] == action
            assert forwarded["params"] == params
            await conn.send(response_frame(
                forwarded["id"], _connector_answer(action, forwarded["params"]),
            ))
            reply = await _next_frame(cli)
            assert reply["id"] == request_id
            assert reply["ok"] is True, reply
            return reply["data"]

        # Default call: params forwarded untouched, legacy answer shape.
        plain = await roundtrip("sys.get_document_source", {"uuid": "page-1"}, "s0")
        assert plain["data"] == "012345678"
        assert "sourceSha256" not in plain

        # Paged + hashed call: every new param reaches the connector intact.
        sys_params = {"maxChars": 1000000, "offset": 2000000, "withHash": True}
        sys_data = await roundtrip("sys.get_document_source", sys_params, "s1")
        assert sys_data["offset"] == 2_000_000
        assert sys_data["totalChars"] == 4_200_000
        assert sys_data["nextOffset"] == 2_000_006
        assert sys_data["sourceSha256"] == "a" * 64

        sch_params = {"includePrimitives": False, "refs": ["R1", "R2"], "offset": 120, "limit": 60, "withHash": True}
        sch_data = await roundtrip("sch.readback", sch_params, "r1")
        assert sch_data["snapshotHash"] == "b" * 64
        assert sch_data["totalComponents"] == 3

        pcb_params = {
            "includePrimitives": True, "refs": ["U1"], "nets": ["GND", "TX"],
            "offset": 120, "limit": 60, "withHash": True, "uuid": "pcb-1",
        }
        pcb_data = await roundtrip("pcb.readback", pcb_params, "r2")
        assert pcb_data["snapshotHash"] == "b" * 64

        await cli.close()
        await conn.close()
        # Let the daemon notice both disconnects before the loop is torn down.
        await asyncio.sleep(0.05)


def test_new_params_are_forwarded_to_the_connector_and_answers_return_unchanged(tmp_path):
    asyncio.run(asyncio.wait_for(_scenario(tmp_path), timeout=20))

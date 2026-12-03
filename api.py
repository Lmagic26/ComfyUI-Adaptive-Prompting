# -*- coding: utf-8 -*-
"""Small HTTP API used by the node's front-end editor."""

from __future__ import annotations

from typing import Any

from aiohttp import web
from server import PromptServer

from . import registry


async def _read_json(request: web.Request) -> dict[str, Any]:
    try:
        data = await request.json()
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


async def get_info(request: web.Request) -> web.Response:
    name = request.query.get("name", "")
    try:
        entry = registry.get_entry(name)
        return web.json_response({"ok": True, **entry})
    except Exception as exc:  # pragma: no cover - defensive
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


async def save_info(request: web.Request) -> web.Response:
    data = await _read_json(request)
    name = str(data.get("name", "") or "").strip()
    trigger = str(data.get("trigger", "") or "")
    preset = str(data.get("preset", "") or "")
    use_trigger = bool(data.get("use_trigger", True))

    try:
        entry = registry.upsert_entry(name, trigger, preset, use_trigger)
    except ValueError as exc:
        return web.json_response({"ok": False, "error": str(exc)}, status=400)
    except Exception as exc:  # pragma: no cover - defensive
        return web.json_response({"ok": False, "error": str(exc)}, status=500)

    return web.json_response({"ok": True, **entry})


async def delete_info(request: web.Request) -> web.Response:
    data = await _read_json(request)
    name = str(data.get("name", "") or "").strip()
    try:
        deleted = registry.delete_entry(name)
    except Exception as exc:  # pragma: no cover - defensive
        return web.json_response({"ok": False, "error": str(exc)}, status=500)

    return web.json_response({"ok": True, "deleted": bool(deleted)})


def register_routes() -> bool:
    """Attach routes to the running PromptServer.

    Returns ``False`` when called before ``PromptServer`` has been created;
    ComfyUI creates the server before loading custom nodes, so in practice this
    returns ``True``.
    """
    instance = getattr(PromptServer, "instance", None)
    if instance is None:
        return False

    routes = instance.routes
    if getattr(instance, "_adaptive_prompt_routes", False):
        return True

    routes.get("/lora_prompt/info")(get_info)
    routes.post("/lora_prompt/save")(save_info)
    routes.post("/lora_prompt/delete")(delete_info)
    instance._adaptive_prompt_routes = True  # type: ignore[attr-defined]
    return True

# -*- coding: utf-8 -*-
"""Registry for the Adaptive Prompting node.

The registry is intentionally stored outside ``custom_nodes`` so that updating
the node package never overwrites user data.  Each LoRA is keyed by its path
relative to the ``loras`` directory, normalized to forward slashes.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any

try:  # ComfyUI imports this module from the ComfyUI root.
    import folder_paths  # type: ignore
except Exception:  # Allows unit tests without a ComfyUI installation.
    folder_paths = None  # type: ignore


REGISTRY_VERSION = 1
REGISTRY_ENV = "ADAPTIVE_PROMPT_REGISTRY"

MODES = ("仅通用提示词", "仅用户提示词", "通用+用户")
DEFAULT_MODE = MODES[2]

_LOCK = threading.RLock()


# ---------------------------------------------------------------------------
# Paths and low-level helpers
# ---------------------------------------------------------------------------


def _comfy_user_dir() -> Path:
    if folder_paths is not None:
        try:
            return Path(folder_paths.get_user_directory())
        except Exception:
            pass
        try:
            return Path(folder_paths.get_input_directory()).parent / "user"
        except Exception:
            pass
    return Path.home() / ".comfyui" / "user"


def registry_path() -> Path:
    """Return the active registry file, honouring an environment override."""
    override = os.environ.get(REGISTRY_ENV)
    if override:
        return Path(override).expanduser().resolve()
    return _comfy_user_dir() / "default" / "lora_prompt" / "registry.json"


def normalize_key(name: str) -> str:
    """Normalize a LoRA path to the canonical registry key."""
    return str(name or "").strip().replace("\\", "/").strip("/")


def _empty_registry() -> dict[str, Any]:
    return {"version": REGISTRY_VERSION, "loras": {}}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def get_lora_list() -> list[str]:
    """Return the LoRA filenames exactly as ComfyUI's combo expects them."""
    if folder_paths is None:
        return []
    try:
        return [str(name) for name in folder_paths.get_filename_list("loras")]
    except Exception:
        return []


def is_known_lora(name: str) -> bool:
    key = normalize_key(name)
    if not key:
        return False
    return any(normalize_key(item) == key for item in get_lora_list())


def _find_key_unlocked(data: dict[str, Any], name: str) -> str | None:
    """Find an existing key, exact match first, then case-insensitive."""
    key = normalize_key(name)
    loras = data.get("loras")
    if not isinstance(loras, dict) or not key:
        return None
    if key in loras:
        return key

    folded = key.casefold()
    for existing in loras:
        if normalize_key(existing).casefold() == folded:
            return existing
    return None


def _read_unlocked() -> dict[str, Any]:
    path = registry_path()
    if not path.is_file():
        return _empty_registry()

    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except Exception:
        # Keep the damaged file for inspection instead of silently deleting it.
        try:
            broken = path.with_name(f"{path.name}.corrupt-{int(time.time())}")
            shutil.copy2(path, broken)
        except Exception:
            pass
        return _empty_registry()

    if not isinstance(data, dict):
        return _empty_registry()
    if not isinstance(data.get("loras"), dict):
        data["loras"] = {}
    data.setdefault("version", REGISTRY_VERSION)
    return data


def _write_unlocked(data: dict[str, Any]) -> None:
    path = registry_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    temp = path.with_name(f".{path.name}.tmp-{os.getpid()}-{threading.get_ident()}")
    try:
        with temp.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())

        if path.is_file():
            try:
                shutil.copy2(path, path.with_name(f"{path.name}.bak"))
            except Exception:
                pass

        os.replace(temp, path)
    finally:
        try:
            if temp.exists():
                temp.unlink()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Public registry API
# ---------------------------------------------------------------------------


def load_registry() -> dict[str, Any]:
    with _LOCK:
        return json.loads(json.dumps(_read_unlocked()))


def get_entry(name: str) -> dict[str, Any]:
    """Return a display-friendly entry for *name* (never raises)."""
    with _LOCK:
        data = _read_unlocked()
        key = _find_key_unlocked(data, name)
        if key is None:
            return {
                "registered": False,
                "name": normalize_key(name),
                "trigger": "",
                "preset": "",
                "use_trigger": True,
            }

        entry = data["loras"].get(key)
        if not isinstance(entry, dict):
            return {
                "registered": False,
                "name": key,
                "trigger": "",
                "preset": "",
                "use_trigger": True,
            }

        return {
            "registered": True,
            "name": key,
            "trigger": str(entry.get("trigger", "") or ""),
            "preset": str(entry.get("preset", "") or ""),
            "use_trigger": bool(entry.get("use_trigger", True)),
            "updated_at": entry.get("updated_at", ""),
        }


def upsert_entry(name: str, trigger: str, preset: str, use_trigger: bool = True) -> dict[str, Any]:
    """Create or replace the entry for *name*.  Raises ValueError if unknown."""
    key = normalize_key(name)
    if not key:
        raise ValueError("LoRA 名称为空")
    if not is_known_lora(key):
        raise ValueError(f"LoRA 不在 loras 目录中：{name}")

    with _LOCK:
        data = _read_unlocked()
        existing_key = _find_key_unlocked(data, key)
        if existing_key is not None:
            key = existing_key
        data["loras"][key] = {
            "trigger": str(trigger or "").strip(),
            "preset": str(preset or "").strip(),
            "use_trigger": bool(use_trigger),
            "updated_at": _now(),
        }
        data["version"] = REGISTRY_VERSION
        _write_unlocked(data)

    return get_entry(key)


def delete_entry(name: str) -> bool:
    with _LOCK:
        data = _read_unlocked()
        key = _find_key_unlocked(data, name)
        if key is None:
            return False
        del data["loras"][key]
        data["version"] = REGISTRY_VERSION
        _write_unlocked(data)
        return True


def fingerprint(name: str) -> str:
    """Stable hash of the selected entry, used by IS_CHANGED."""
    entry = get_entry(name)
    payload = json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Prompt composition (pure, easy to test)
# ---------------------------------------------------------------------------


def _clean(value: Any) -> str:
    return str(value or "").strip()


def compose_prompt(
    trigger: str,
    preset: str,
    user: str,
    use_trigger: bool,
    mode: str,
    separator: str = ", ",
    fallback_to_user: bool = True,
) -> str:
    """Compose the final prompt according to the node's truth table."""
    trigger_text = _clean(trigger) if use_trigger else ""
    preset_text = _clean(preset)
    user_text = _clean(user)
    selected_mode = mode if mode in MODES else DEFAULT_MODE
    sep = "" if separator is None else str(separator)

    parts: list[str] = []
    if trigger_text:
        parts.append(trigger_text)

    if selected_mode == "仅通用提示词":
        if preset_text:
            parts.append(preset_text)
        elif fallback_to_user and user_text:
            parts.append(user_text)
    elif selected_mode == "仅用户提示词":
        if user_text:
            parts.append(user_text)
    else:  # 通用+用户
        if preset_text:
            parts.append(preset_text)
        if user_text:
            parts.append(user_text)

    return sep.join(parts).strip()

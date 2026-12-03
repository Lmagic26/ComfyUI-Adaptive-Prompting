# -*- coding: utf-8 -*-
"""Adaptive Prompting node.

The node only chooses a LoRA and composes its prompt.  Loading the LoRA stays
with the native ``LoraLoaderModelOnly`` / ``LoraLoader`` nodes; the
``LORA_NAME`` output is a wildcard string that can be connected to their
``lora_name`` input after converting that widget to an input.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from . import registry


class AdaptivePrompt:
    CATEGORY = "prompt"
    FUNCTION = "build"
    RETURN_TYPES = ("STRING", "*")
    RETURN_NAMES = ("PROMPT", "LORA_NAME")
    OUTPUT_TOOLTIPS = (
        "最终提示词，接到 CLIPTextEncode 的 text。",
        "选中的 LoRA 相对路径，接到原生 LoRA Loader 的 lora_name。",
    )
    DESCRIPTION = (
        "选择一个 LoRA，自动带出它的触发词与通用提示词；"
        "可切换只输出通用词、只输出用户词、或两者合并。"
    )

    @classmethod
    def INPUT_TYPES(cls) -> dict[str, Any]:
        loras = registry.get_lora_list() or [""]
        return {
            "required": {
                "lora_name": (
                    loras,
                    {
                        "tooltip": "选择要使用的主 LoRA；路径相对 ComfyUI 的 loras 目录。",
                    },
                ),
                "use_trigger": (
                    "BOOLEAN",
                    {
                        "default": True,
                        "label_on": "使用触发词",
                        "label_off": "不使用触发词",
                        "tooltip": "关闭后即使该 LoRA 注册了触发词也不会输出。",
                    },
                ),
                "prompt_mode": (
                    list(registry.MODES),
                    {
                        "default": registry.DEFAULT_MODE,
                        "tooltip": "选择最终提示词由哪些部分组成。",
                    },
                ),
                "trigger_words": (
                    "STRING",
                    {
                        "default": "",
                        "multiline": True,
                        "placeholder": "该 LoRA 注册的触发词（只读预览）",
                        "tooltip": "只读预览；修改请点节点底部“编辑 LoRA 提示词”。",
                    },
                ),
                "preset_prompt": (
                    "STRING",
                    {
                        "default": "",
                        "multiline": True,
                        "placeholder": "该 LoRA 注册的通用提示词",
                        "tooltip": "注册值；直接编辑会变成仅本工作流的临时修改。",
                    },
                ),
                "user_prompt": (
                    "STRING",
                    {
                        "default": "",
                        "multiline": True,
                        "placeholder": "在这里写本次想补充的提示词",
                        "tooltip": "和 Text 节点一样自由书写，不受注册表影响。",
                    },
                ),
                "preset_override": (
                    "BOOLEAN",
                    {
                        "default": False,
                        "label_on": "使用临时修改",
                        "label_off": "使用注册值",
                        "tooltip": "编辑通用提示词后会自动打开；关闭则恢复注册值。",
                    },
                ),
                "separator": (
                    "STRING",
                    {
                        "default": ", ",
                        "tooltip": "各段提示词之间的连接符。",
                    },
                ),
                "fallback_to_user": (
                    "BOOLEAN",
                    {
                        "default": True,
                        "label_on": "通用词为空时回退到用户词",
                        "label_off": "通用词为空就留空",
                        "tooltip": "仅“仅通用提示词”模式生效。",
                    },
                ),
            }
        }

    @classmethod
    def VALIDATE_INPUTS(cls, lora_name: str = "", prompt_mode: str = "", **kwargs: Any) -> Any:
        if not lora_name:
            return "没有可用的 LoRA，请检查 ComfyUI/models/loras 目录。"
        if not registry.is_known_lora(lora_name):
            return f"LoRA 不在 loras 目录中：{lora_name}"
        if prompt_mode and prompt_mode not in registry.MODES:
            return f"未知的提示词模式：{prompt_mode}"
        return True

    def build(
        self,
        lora_name: str,
        use_trigger: bool,
        prompt_mode: str,
        trigger_words: str,
        preset_prompt: str,
        user_prompt: str,
        preset_override: bool,
        separator: str,
        fallback_to_user: bool,
    ) -> tuple[str, str]:
        entry = registry.get_entry(lora_name)

        # The preview widget is not trusted as data; the registry is the source
        # of truth unless the user explicitly enabled the temporary override.
        preset = preset_prompt if preset_override else entry.get("preset", "")
        trigger = entry.get("trigger", "")

        prompt = registry.compose_prompt(
            trigger=trigger,
            preset=preset,
            user=user_prompt,
            use_trigger=bool(use_trigger),
            mode=prompt_mode,
            separator=separator,
            fallback_to_user=bool(fallback_to_user),
        )
        return (prompt, lora_name)

    @classmethod
    def IS_CHANGED(
        cls,
        lora_name: str = "",
        use_trigger: bool = True,
        prompt_mode: str = "",
        trigger_words: str = "",
        preset_prompt: str = "",
        user_prompt: str = "",
        preset_override: bool = False,
        separator: str = ", ",
        fallback_to_user: bool = True,
        **kwargs: Any,
    ) -> str:
        payload = {
            "entry": registry.get_entry(lora_name),
            "use_trigger": bool(use_trigger),
            "prompt_mode": prompt_mode,
            "preset_prompt": preset_prompt,
            "user_prompt": user_prompt,
            "preset_override": bool(preset_override),
            "separator": separator,
            "fallback_to_user": bool(fallback_to_user),
        }
        blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha1(blob.encode("utf-8")).hexdigest()

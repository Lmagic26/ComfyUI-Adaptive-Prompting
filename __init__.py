# -*- coding: utf-8 -*-
"""ComfyUI-Adaptive-Prompting

Choose a LoRA, bring its trigger words and preset prompt with it, and let the
native LoRA loader do the actual model patching.
"""

from __future__ import annotations

import logging

from .api import register_routes
from .nodes import AdaptivePrompt

LOGGER = logging.getLogger(__name__)

NODE_CLASS_MAPPINGS = {
    "AdaptivePrompt": AdaptivePrompt,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "AdaptivePrompt": "Adaptive Prompt",
}

WEB_DIRECTORY = "./js"

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]

if not register_routes():
    LOGGER.warning(
        "Adaptive Prompt: PromptServer was not ready; "
        "the prompt registry HTTP API is unavailable."
    )

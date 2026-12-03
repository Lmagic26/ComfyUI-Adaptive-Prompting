import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const NODE_NAME = "AdaptivePrompt";
const API_BASE = "/lora_prompt";

const STATUS_META = {
  unregistered: { label: "未注册", color: "#e74c3c" },
  empty: { label: "已注册·空", color: "#f39c12" },
  synced: { label: "已同步", color: "#2ecc71" },
  modified: { label: "临时修改", color: "#f1c40f" },
  error: { label: "读取失败", color: "#e67e22" },
};

function getWidget(node, name) {
  return node.widgets?.find((widget) => widget.name === name);
}

function getWidgetElement(widget) {
  return widget?.inputEl || widget?.element || widget?.domElement || null;
}

function setWidgetValue(widget, value) {
  if (!widget) return;
  widget.value = value ?? "";
  const element = getWidgetElement(widget);
  if (element && "value" in element) {
    element.value = value ?? "";
  }
}

async function readJson(response) {
  let payload = null;
  try {
    payload = await response.json();
  } catch (error) {
    payload = null;
  }
  if (!response.ok) {
    const message = payload?.error || payload?.message || `HTTP ${response.status}`;
    throw new Error(message);
  }
  return payload;
}

async function fetchInfo(name) {
  const response = await api.fetchApi(
    `${API_BASE}/info?name=${encodeURIComponent(name || "")}`,
    { cache: "no-store" }
  );
  return readJson(response);
}

async function saveInfo(payload) {
  const response = await api.fetchApi(`${API_BASE}/save`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return readJson(response);
}

async function deleteInfo(name) {
  const response = await api.fetchApi(`${API_BASE}/delete`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  return readJson(response);
}

async function refreshNode(node, options = {}) {
  const loraWidget = getWidget(node, "lora_name");
  const loraName = loraWidget?.value || "";

  const token = (node._apToken || 0) + 1;
  node._apToken = token;

  let info;
  try {
    info = await fetchInfo(loraName);
  } catch (error) {
    console.warn("[AdaptivePrompt] 读取注册表失败", error);
    if (node._apToken === token) {
      node._apInfo = null;
      node._apStatus = "error";
      node.setDirtyCanvas(true, true);
    }
    return;
  }

  if (node._apToken !== token) return;

  node._apInfo = info;
  node._apLastLora = loraName;

  const triggerWidget = getWidget(node, "trigger_words");
  const presetWidget = getWidget(node, "preset_prompt");
  const overrideWidget = getWidget(node, "preset_override");
  const useTriggerWidget = getWidget(node, "use_trigger");

  setWidgetValue(triggerWidget, info.trigger || "");

  // Switching to another LoRA always drops the previous temporary edit.
  if (options.loraChanged && overrideWidget) {
    overrideWidget.value = false;
  }

  const override = Boolean(overrideWidget?.value);
  if (!override || options.forcePreset) {
    setWidgetValue(presetWidget, info.preset || "");
    if (overrideWidget && options.forcePreset) {
      overrideWidget.value = false;
    }
  }

  if (options.applyTriggerDefault && info.registered && useTriggerWidget) {
    useTriggerWidget.value = Boolean(info.use_trigger);
  }

  if (!info.registered) {
    node._apStatus = "unregistered";
  } else if (override && !options.forcePreset) {
    node._apStatus = "modified";
  } else if (!info.trigger && !info.preset) {
    node._apStatus = "empty";
  } else {
    node._apStatus = "synced";
  }

  node._apReady = true;
  node.setDirtyCanvas(true, true);
}

function drawStatus(node, ctx) {
  const meta = STATUS_META[node._apStatus];
  if (!meta || node.flags?.collapsed) return;

  const titleHeight = globalThis.LiteGraph?.NODE_TITLE_HEIGHT ?? 30;
  const width = node.size?.[0] ?? 0;
  if (width <= 0) return;

  ctx.save();
  ctx.font = "12px sans-serif";
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";

  const textWidth = ctx.measureText(meta.label).width;
  const x = width - 10;
  const y = -titleHeight / 2;

  ctx.fillStyle = meta.color;
  ctx.beginPath();
  ctx.arc(x - textWidth - 8, y, 4, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = "#d8d8d8";
  ctx.fillText(meta.label, x, y);
  ctx.restore();
}

function ensureStyles() {
  if (document.getElementById("adaptive-prompt-styles")) return;

  const style = document.createElement("style");
  style.id = "adaptive-prompt-styles";
  style.textContent = `
    .ap-overlay {
      position: fixed;
      inset: 0;
      z-index: 10000;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 16px;
      background: rgba(0, 0, 0, 0.62);
      font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
    }
    .ap-modal {
      width: min(720px, calc(100vw - 32px));
      max-height: min(88vh, 860px);
      overflow: auto;
      padding: 18px 20px 16px;
      color: #efefef;
      background: #232323;
      border: 1px solid #4a4a4a;
      border-radius: 12px;
      box-shadow: 0 18px 60px rgba(0, 0, 0, 0.55);
    }
    .ap-modal h3 {
      margin: 0 0 4px;
      font-size: 17px;
      font-weight: 600;
    }
    .ap-sub {
      margin-bottom: 14px;
      color: #a9a9a9;
      font-size: 12px;
      overflow-wrap: anywhere;
    }
    .ap-field {
      display: block;
      margin: 12px 0 4px;
      color: #cfcfcf;
      font-size: 12px;
      font-weight: 600;
    }
    .ap-modal textarea {
      box-sizing: border-box;
      width: 100%;
      min-height: 92px;
      padding: 8px 10px;
      color: #f1f1f1;
      background: #161616;
      border: 1px solid #4d4d4d;
      border-radius: 7px;
      font: 13px/1.5 inherit;
      resize: vertical;
    }
    .ap-modal textarea:focus {
      outline: none;
      border-color: #6d9eff;
    }
    .ap-check {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-top: 12px;
      color: #d6d6d6;
      font-size: 12px;
    }
    .ap-check input {
      accent-color: #6d9eff;
    }
    .ap-error {
      min-height: 16px;
      margin-top: 10px;
      color: #ff8a80;
      font-size: 12px;
      white-space: pre-wrap;
    }
    .ap-actions {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-top: 14px;
    }
    .ap-actions .ap-spacer {
      flex: 1;
    }
    .ap-actions button {
      padding: 7px 14px;
      color: #eee;
      background: #3b3b3b;
      border: 1px solid #555;
      border-radius: 7px;
      font: 13px inherit;
      cursor: pointer;
    }
    .ap-actions button:hover {
      background: #4a4a4a;
    }
    .ap-actions button[data-act="save"] {
      color: #fff;
      background: #2f6fde;
      border-color: #2f6fde;
    }
    .ap-actions button[data-act="save"]:hover {
      background: #3b7cf0;
    }
    .ap-actions button[data-act="delete"] {
      color: #ff9d95;
      background: transparent;
      border-color: #70413e;
    }
  `;
  document.head.appendChild(style);
}

async function openEditor(node) {
  const loraWidget = getWidget(node, "lora_name");
  const loraName = loraWidget?.value || "";
  if (!loraName) {
    alert("请先选择一个 LoRA。");
    return;
  }

  let info;
  try {
    info = await fetchInfo(loraName);
  } catch (error) {
    alert(`读取 LoRA 提示词档案失败：${error.message}`);
    return;
  }

  ensureStyles();

  const overlay = document.createElement("div");
  overlay.className = "ap-overlay";
  overlay.innerHTML = `
    <div class="ap-modal" role="dialog" aria-modal="true">
      <h3>LoRA 提示词档案</h3>
      <div class="ap-sub"></div>
      <label class="ap-field">触发词</label>
      <textarea class="ap-trigger" spellcheck="false"></textarea>
      <label class="ap-check"><input class="ap-use" type="checkbox" /> 默认启用触发词</label>
      <label class="ap-field">通用提示词</label>
      <textarea class="ap-preset" spellcheck="false"></textarea>
      <div class="ap-error"></div>
      <div class="ap-actions">
        <button type="button" data-act="delete">删除档案</button>
        <span class="ap-spacer"></span>
        <button type="button" data-act="cancel">取消</button>
        <button type="button" data-act="save">保存</button>
      </div>
    </div>
  `;

  overlay.querySelector(".ap-sub").textContent = info.registered
    ? `${loraName} · 已注册`
    : `${loraName} · 尚未注册`;
  const triggerEl = overlay.querySelector(".ap-trigger");
  const presetEl = overlay.querySelector(".ap-preset");
  const useEl = overlay.querySelector(".ap-use");
  const errorEl = overlay.querySelector(".ap-error");

  triggerEl.value = info.trigger || "";
  presetEl.value = info.preset || "";
  useEl.checked = info.use_trigger !== false;

  const close = () => {
    document.removeEventListener("keydown", onKeyDown);
    overlay.remove();
  };

  const onKeyDown = (event) => {
    if (event.key === "Escape") close();
  };
  document.addEventListener("keydown", onKeyDown);

  overlay.addEventListener("mousedown", (event) => {
    if (event.target === overlay) close();
  });

  overlay.querySelector('[data-act="cancel"]').addEventListener("click", close);

  overlay.querySelector('[data-act="save"]').addEventListener("click", async () => {
    errorEl.textContent = "";
    try {
      await saveInfo({
        name: loraName,
        trigger: triggerEl.value,
        preset: presetEl.value,
        use_trigger: useEl.checked,
      });
      close();
      await refreshNode(node, { forcePreset: true });
    } catch (error) {
      errorEl.textContent = error.message;
    }
  });

  overlay.querySelector('[data-act="delete"]').addEventListener("click", async () => {
    if (!confirm(`删除 ${loraName} 的提示词档案？`)) return;
    errorEl.textContent = "";
    try {
      await deleteInfo(loraName);
      close();
      await refreshNode(node, { forcePreset: true });
    } catch (error) {
      errorEl.textContent = error.message;
    }
  });

  document.body.appendChild(overlay);
  presetEl.focus();
  presetEl.setSelectionRange(presetEl.value.length, presetEl.value.length);
}

function setupNode(node) {
  if (node._apSetup || node._apSetupPending) return;

  let attempts = 0;
  const trySetup = () => {
    const loraWidget = getWidget(node, "lora_name");
    if (!loraWidget) {
      attempts += 1;
      if (attempts < 40) {
        node._apSetupPending = true;
        setTimeout(trySetup, 50);
      }
      return;
    }

    node._apSetupPending = false;
    node._apSetup = true;

    const triggerWidget = getWidget(node, "trigger_words");
    const triggerElement = getWidgetElement(triggerWidget);
    if (triggerElement) {
      triggerElement.readOnly = true;
      triggerElement.title = "触发词请通过“编辑 LoRA 提示词”修改";
      triggerElement.style.opacity = "0.82";
    }

    const presetWidget = getWidget(node, "preset_prompt");
    const presetElement = getWidgetElement(presetWidget);
    const overrideWidget = getWidget(node, "preset_override");
    if (presetElement) {
      presetElement.addEventListener("input", () => {
        if (overrideWidget && !overrideWidget.value) {
          overrideWidget.value = true;
          overrideWidget.callback?.(true);
        }
        node._apStatus = "modified";
        node.setDirtyCanvas(true, true);
      });
    }

    const originalLoraCallback = loraWidget.callback;
    loraWidget.callback = function (value) {
      const result = originalLoraCallback?.apply(this, arguments);
      const changed = node._apLastLora !== value;
      node._apLastLora = value;
      refreshNode(node, {
        loraChanged: changed,
        applyTriggerDefault: changed && Boolean(node._apReady),
      });
      return result;
    };

    if (overrideWidget) {
      const originalOverrideCallback = overrideWidget.callback;
      overrideWidget.callback = function (value) {
        const result = originalOverrideCallback?.apply(this, arguments);
        if (!value) {
          refreshNode(node, { forcePreset: true });
        } else {
          node._apStatus = "modified";
          node.setDirtyCanvas(true, true);
        }
        return result;
      };
    }

    const button = node.addWidget("button", "编辑 LoRA 提示词", null, () => openEditor(node), {
      serialize: false,
    });
    if (button) button.serialize = false;

    node.size = [Math.max(node.size?.[0] ?? 0, 440), Math.max(node.size?.[1] ?? 0, 520)];

    queueMicrotask(() => refreshNode(node));
  };

  trySetup();
}

app.registerExtension({
  name: "AdaptivePrompt.Editor",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== NODE_NAME) return;

    const originalCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const result = originalCreated?.apply(this, arguments);
      setupNode(this);
      return result;
    };

    const originalConfigure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const result = originalConfigure?.apply(this, arguments);
      this._apLastLora = getWidget(this, "lora_name")?.value || "";
      const state = this.__adaptivePrompt;
      if (state) {
        // A workflow can save a temporary preset together with preset_override=true.
        // In that case keep the saved text; do not replace it with the registry value.
        state.dirty = Boolean(getWidget(this, "preset_override")?.value);
      }
      queueMicrotask(() => refreshNode(this, { loraChanged: false }));
      return result;
    };

    const originalDraw = nodeType.prototype.onDrawForeground;
    nodeType.prototype.onDrawForeground = function (ctx) {
      const result = originalDraw?.apply(this, arguments);
      drawStatus(this, ctx);
      return result;
    };
  },
});

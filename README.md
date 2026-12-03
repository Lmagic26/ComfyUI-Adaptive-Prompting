# ComfyUI-Adaptive-Prompting

Bind a LoRA selection to its trigger words and preset prompt; the native loader still does the patching.

一个「主 LoRA + 提示词」选择器节点：选中某个 LoRA 时，节点自动带出该 LoRA 的触发词与通用提示词，并按所选模式拼成最终 prompt。

节点只负责「选 LoRA」与「拼提示词」，**不加载 LoRA**。模型 patch 仍由 ComfyUI 原生的 `LoraLoaderModelOnly` / `LoraLoader` 完成，因此 Flux、SDXL、Qwen-Image 等不同底座可以各用各自的加载器。

## 设计动机

此前的常见做法是用一串 Text 节点、开关与 `showAnything` 手工做多路复用。选 LoRA 与选提示词是两个独立动作，容易对不上；每增加一个 LoRA 还要多接一组线。

本节点把「LoRA → 触发词 → 通用提示词」绑定为一条档案：

- 下拉选择 LoRA；
- 首次使用时点击「编辑 LoRA 提示词」，注册触发词与通用提示词；
- 之后切换到该 LoRA，两个文本框自动刷新；
- 一个模式开关决定最终输出：只要通用词、只要用户词、或两者都要；
- 触发词有独立开关，未注册触发词时该开关不产生任何效果；
- 自由提示词框与普通 Text 节点等价，可随时填写。

## 安装

将整个 `ComfyUI-Adaptive-Prompting` 目录放入 `custom_nodes`：

```
ComfyUI/custom_nodes/ComfyUI-Adaptive-Prompting
```

重启 ComfyUI 并刷新页面。节点位于 `prompt → Adaptive Prompt`。

## 接线

以 Flux 的 model-only LoRA 为例：

```
UNETLoader ── MODEL ──> LoraLoaderModelOnly ── MODEL ──> KSampler
                              ▲
                              │ lora_name（先右键 Convert to input）
                              │
Adaptive Prompt ── LORA_NAME ─┘
        │
        └── PROMPT ──> CLIPTextEncode ──> 正面条件
```

接线要点：

1. 在原生 `LoraLoaderModelOnly`（或 `LoraLoader`）的 `lora_name` 上右键，选择 **Convert to input**，该下拉变为输入口。
2. 将本节点的 `LORA_NAME` 接到该输入口。节点输出为 `*` 通配类型，ComfyUI 允许其连接 COMBO 输入。
3. `PROMPT` 接 `CLIPTextEncode` 的 `text`。
4. 若主 LoRA 同时修改 CLIP（例如 SDXL 的常规 LoRA），加载器改用 `LoraLoader`，将其 `CLIP` 输出接到 `CLIPTextEncode` 的 `clip`；本节点无需改动。
5. 副 LoRA 继续用原生加载器串在主 LoRA 之后，不参与提示词，也无需注册。

## 示例工作流

包内自带一个可直接拖入 ComfyUI 的示例：`examples/adaptive_prompt_example.json`。

示例使用 Flux2-klein-4B（`flux-2-klein-4b-int8-convrot` + `qwen3-4b_int8_convrot_fp16emixed` + `flux2-vae`），已完成以下接线：

- `Adaptive Prompt.LORA_NAME` → `LoraLoaderModelOnly.lora_name`（该输入已转为输入口）；
- `Adaptive Prompt.PROMPT` → `CLIPTextEncode.text`；
- 采样 4 步、512×512，仅用于快速验证，正式出图需调高步数与分辨率。

示例选用的 LoRA 为 `4B美妆精修.safetensors`，本机不存在时替换为自己的即可。首次打开时若节点显示「未注册」，点击「编辑 LoRA 提示词」注册后即生效。

在 ComfyUI 0.42.5 + Flux2-klein-4B 上，以 1 步、512×512 跑通过完整链路（UNET/CLIP/VAE → 主 LoRA → Adaptive Prompt → 采样 → VAE 解码 → SaveImage），输出正常。下图为示例文件默认 4 步的输出：

![示例输出](examples/adaptive_prompt_example_preview.png)

## 参数

| 参数 | 说明 |
| --- | --- |
| `lora_name` | 主 LoRA，路径相对 `ComfyUI/models/loras`，支持子目录。 |
| `use_trigger` | 是否将该 LoRA 的触发词加入最终 prompt。关闭后即使已注册触发词也不输出。 |
| `prompt_mode` | `仅通用提示词` / `仅用户提示词` / `通用+用户`，默认 `通用+用户`。 |
| `trigger_words` | 触发词只读预览；修改需点击「编辑 LoRA 提示词」。 |
| `preset_prompt` | 通用提示词。直接修改会变为「仅本工作流的临时修改」，不写回注册表。 |
| `user_prompt` | 自由提示词，与 Text 节点等价。 |
| `preset_override` | 是否使用上述临时修改。编辑 `preset_prompt` 会自动打开；关闭则恢复注册值。 |
| `separator` | 各段之间的连接符，默认 `, `。 |
| `fallback_to_user` | 仅「仅通用提示词」模式：通用词为空时是否回退到用户词。 |

### 模式真值表

| 模式 | 触发词开 | 输出 |
| --- | --- | --- |
| 仅通用提示词 | 开 | 触发词 + 通用词 |
| 仅通用提示词 | 关 | 通用词 |
| 仅用户提示词 | 开 | 触发词 + 用户词 |
| 仅用户提示词 | 关 | 用户词 |
| 通用+用户 | 开 | 触发词 + 通用词 + 用户词 |
| 通用+用户 | 关 | 通用词 + 用户词 |

顺序固定为：触发词 → 通用词 → 用户词。触发词始终在最前；未注册触发词时，开关为空操作。

## 注册提示词

1. 选中尚未注册的 LoRA，节点标题栏右侧显示红色「未注册」。
2. 点击节点底部的「编辑 LoRA 提示词」。
3. 填写触发词与通用提示词，勾选「默认启用触发词」，保存。
4. 节点立即刷新，标题栏变为绿色「已同步」。

注册表位于：

```
ComfyUI/user/default/lora_prompt/registry.json
```

该文件**不在** `custom_nodes` 内，更新或重装节点不会覆盖数据。文件为普通 JSON，可手动备份、迁移或用脚本批量导入。

结构如下：

```json
{
  "version": 1,
  "loras": {
    "风格/某LoRA.safetensors": {
      "trigger": "mzjx, watercolor",
      "preset": "a watercolor illustration, soft edges, ...",
      "use_trigger": true,
      "updated_at": "2026-12-02T04:00:00+0800"
    }
  }
}
```

LoRA 的 key 为相对 `loras` 目录的路径，统一使用 `/`。节点输出 `LORA_NAME` 时使用 ComfyUI 列表中的原始字符串（Windows 下为 `\`），因此可精确匹配原生加载器的 COMBO。

## 临时修改与注册值

两者相互独立：

- **注册值**：写入 `registry.json`，所有工作流共用。
- **临时修改**：仅存在于当前节点的 `preset_prompt` 控件，随工作流保存，但不写回注册表。

由此：

- 需要长期修改时，打开「编辑 LoRA 提示词」并保存。
- 仅针对当前出图试验时，直接修改节点内的 `preset_prompt`，会出现「临时修改」标记；关闭 `preset_override` 即可恢复注册值。
- 切换 LoRA 时临时修改被丢弃，自动加载新 LoRA 的注册值，避免将上一个 LoRA 的词带到下一个。

## 缓存行为

ComfyUI 按输入缓存节点。注册表为外部文件，修改后若节点不重新执行，输出仍是旧 prompt。本节点的 `IS_CHANGED` 将「当前 LoRA 的档案 + 所有相关输入」一并哈希，因此：

- 修改注册表 → 下一次执行重新计算；
- 修改 `user_prompt`、模式或开关 → 正常重新计算；
- 仅修改工作流中的其他节点 → 不会触发重跑。

## 已知限制

- 不加载 LoRA、不合并 LoRA、不处理 strength；这些均由原生加载器负责。
- 一个 Adaptive Prompt 节点管理一个主 LoRA。
- 触发词框只读；修改触发词需通过注册弹窗。
- 临时修改随工作流保存（ComfyUI widget 的默认行为），只是不进入注册表。
- 需要前端支持 `addDOMWidget` 与多行 STRING（本节点按 0.42.5 的前端实现编写）。

## 排错

**原生加载器的 `lora_name` 无法连线**

该输入默认是下拉控件。右键选择 **Convert to input** 转为输入口后，下拉消失，选择权完全交由本节点，同时避免「节点里选 A、加载器里选 B」的不一致。

**触发词文本框不可编辑**

触发词是 LoRA 档案的一部分，应与通用词一同注册，以避免仅修改当前工作流导致「这个 LoRA 究竟该用什么触发词」的混乱。修改请点击「编辑 LoRA 提示词」。

**主 LoRA 被旁路后 prompt 仍然描述它**

将加载器 bypass 的同时，把模式切换为「仅用户提示词」。

**一个工作流需要多个 LoRA**

可以，但本节点只管理一个「主 LoRA」的提示词。副 LoRA 用原生加载器串在其后，不注册、不参与 prompt。多 LoRA 的触发词与通用词混在一起容易互相污染，因此这一限制是刻意的。

**LoRA 改名或移动后档案失效**

档案按相对路径存储。改名后旧 key 不会自动跟随，需要重新注册；旧条目可在 JSON 中手动清理。

**不同底座是否都可用**

节点不关心底座，只输出字符串；加载器按底座选择即可。需要注意不同底座的文本编码器 token 上限不同（SDXL CLIP 约 77，Flux 的 T5/Qwen 约 512），通用词过长时需自行控制。

## 文件结构

```
ComfyUI-Adaptive-Prompting/
├── __init__.py        # 节点注册、路由注册
├── nodes.py           # AdaptivePrompt 节点
├── registry.py        # 注册表读写、prompt 拼接
├── api.py             # /lora_prompt/info|save|delete
├── js/
│   └── adaptive_prompt.js   # 状态标记、只读触发词、编辑弹窗
├── examples/
│   ├── adaptive_prompt_example.json          # 可直接加载的示例工作流
│   └── adaptive_prompt_example_preview.png   # 示例输出预览
└── README.md
```

## 版本

- 0.1.0 — 初版：LoRA 档案注册、触发词与通用词拼接、三种模式、临时修改、`IS_CHANGED` 缓存联动、HTTP 注册接口、前端编辑弹窗。

## 许可

MIT，见 `LICENSE`。

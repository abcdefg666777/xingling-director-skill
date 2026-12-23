# xingling-director-skill

> **「星零AI小课堂」19 期实战打磨的 AI 编程短视频全自动生产 Agent Skill**
> 涵盖 **纯白苹果上下双模块高频连贯动效（Remotion 1080×1440）**、**第 0 秒真实视频冲击**、**英文官网原位无损中文化 2× 抓图**、**IndexTTS 2.5 高清短句配音与人声清晰度润色**、**纯数学苹果质感 UI 拟音合成**、**16 帧全片质检闭环** 与 **无缝跨 Agent 交接手册**。

兼容 **Antigravity / Claude Code / Codex / Cursor** 等支持 `SKILL.md` 规范的 AI Agent。

---

## 核心特性

- **纯白苹果上下双模块 + 2 秒高频连贯节奏**：锁定 `1080×1440`（3:4 竖屏）极简留白视觉，上模块（520px）承接高清实拍视频/人物/官网特写，下模块（504px）承接液态玻璃交互与对比卡；第 0～3 秒视频冲击直入，前 10 秒 4～5 拍连贯切换，彻底告别「10 秒静态 PPT」与「土味 Emoji / 满屏大色块」。
- **英文官网原位无损中文化抓图（`scripts/web_capture.py`）**：基于本机无头 Chrome + Playwright（隔离空白分身，不碰个人浏览器配置），在提取完原始 DOM 真实数据后、正式截图与测坐标前，将英文标题/导语/表头/免责条款原位替换为地道中文再截 2× 超清图，同时自动排除图标字体与代码块防乱码。
- **IndexTTS 2.5 高清短句配音引擎（`scripts/build_audio_indextts25.py`）**：针对中文短视频调优的短句采样参数（`durationFactor=1.04`, `temperature=0.50`, `topP=0.65`, `topK=15`），内置 85Hz 高通去闷 + 3.6kHz 人声咬字清晰度润色 + 极克制轻电音氛围底乐（`-26 dB`）+ 30fps 声波包络导出。
- **零版权苹果质感物理 UI 拟音生成器（`scripts/generate_apple_sfx.py`）**：纯数学合成 8 枚 24kHz PCM16 苹果质感物理拟音（`apple_pop` / `apple_whoosh` / `apple_tick` / `apple_flip` / `apple_slam` / `apple_switch` / `apple_chime_rise` / `apple_slash`）。
- **19 期血泪避坑与无缝交接手册**：把视频黑帧、长句吞字、英文 H1 漏翻、Remotion 定位、Windows `.cmd` 中文乱码等实战踩坑全部沉淀进 `references/handover_pitfalls.md`，新 Agent 读完 `SKILL.md` 即可直接上岗。

---

## 目录结构

```text
skills/xingling-director/
├── SKILL.md                                 # 主技能入口（五条红线 + 6 步生产流水线）
├── references/
│   ├── visual_and_cover_spec.md             # 纯白苹果上下双模块坐标规范 & 3:4 高点击封面标准
│   ├── audio_and_capture_runbook.md         # 配音、原位中文抓图、Remotion 渲染与抖音 CLI 手册
│   └── handover_pitfalls.md                 # 19 期实战血泪避坑清单
└── scripts/
    ├── web_capture.py                       # 英文官网原位无损中文化 2× 抓图与坐标提取器
    ├── build_audio_indextts25.py            # IndexTTS 2.5 高清短句配音 + 清晰度 EQ + 混音引擎
    └── generate_apple_sfx.py                # 纯数学苹果质感 UI 物理拟音库生成器
```

---

## 快速安装与使用

### 1. 安装到你的 Agent 工作区
将 `skills/xingling-director` 复制到项目根目录的 `.agents/skills/`（项目级）或全局技能目录：

```bash
git clone https://github.com/abcdefg666777/xingling-director-skill.git
# 项目级安装（推荐）
cp -r xingling-director-skill/skills/xingling-director <你的视频项目目录>/.agents/skills/
```

### 2. 一句话激活交接
在新对话中直接告诉 Agent：
> `先读取 xingling-director 技能完成交接，接下来帮我制作新一期 3:4 AI 科技短视频。`

### 3. 环境变量（可选）
脚本均已脱敏，通过环境变量指定你的本地路径即可运行：
- `XINGLING_WORKSPACE`：视频项目工作区根目录（默认当前目录）
- `INDEXTTS_ROOT`：本地 IndexTTS 2.5 目录
- `INDEXTTS_CACHE`：IndexTTS 缓存目录
- `XINGLING_SFX_DIR`：拟音库输出目录（默认 `<WORKSPACE>/assets/sfx`）

---

## License

[MIT](./LICENSE)

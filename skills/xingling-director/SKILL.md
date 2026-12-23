---
name: xingling-director
description: >-
  「星零AI小课堂」完整短视频与 3:4 高点击封面生产总控与一键交接技能。涵盖纯白苹果上下双模块高频连贯动效、
  第 0 秒真实视频冲击、英文官网原位无损中文化抓图、IndexTTS 2.5 高清短句配音与亲耳复听质检、
  Remotion 1080×1440 渲染与 16 帧视觉验收、以及独立隔离的抖音 Open CLI 运营查询。
  凡制作新一期视频、润色选题文案、抓真实素材、配音质检、渲染封面或新 Agent 接手本账号时必须先激活本技能。
---

# 星零AI小课堂 · 总导演与无缝交接技能（V6.0 定版）

> **交接说明**：新 Agent 接手本账号时，先通读本文件，再按需查阅同目录 `references/` 下对应手册，即可 100% 复现前 19 期打磨出的成熟工业化出片水准，无需翻旧聊天记录。

---

## 一、五条绝对红线（每次任务开始前默念）

1. **目录与缓存绝对隔离**：所有代码、素材、配音、临时缓存、封面与成片 **100% 锁定在 `<WORKSPACE>\`**，严禁写 C 盘、严禁触碰其他账号目录、**永不覆盖 `output\` 历史成片**。执行任何脚本或渲染前必设：
   ```powershell
   $env:TEMP='<WORKSPACE>\.tmp'; $env:TMP='<WORKSPACE>\.tmp'; $env:NPM_CONFIG_CACHE='<WORKSPACE>\.npm-cache'
   ```
2. **先核查润色、等用户点头再动工**：收到用户发的选题、大纲或初稿后，**严禁直接抓图配音**；必须先做「三方事实核查 + 口播顺口度/黄金 3 秒润色」，发用户过目确认后再启动制作（用户极度厌恶长篇大论，方案汇报要精炼直给）。
3. **纯白苹果上下双模块 + 第 0 秒视频冲击 + 2 秒高频连贯**：
   - 保持本号标志性的 **1080×1440（3:4 竖屏）纯白苹果上下双模块**（上 `520px` 视频/实拍/人物/官网特写 + 下 `504px` 苹果液态玻璃交互/实证卡），**绝不退化成无呼吸感的粗笨巨字或土味高饱和大色块**；
   - **第 0～3 秒只要有可用真实视频素材（`<OffthreadVideo>`），一律直接放上模块开场打视觉冲击**；
   - **前 10 秒拆 4～5 拍连贯演进（平均 ~2 秒一换）**，严禁同一组上下模块干站不动 10 秒；
   - **零系统 Emoji**：严禁写 `🏦🔒⚡⚠️💀📈` 等系统 Emoji（Windows 下渲染极丑），全片统一用 `lucide-react` 矢量图标、官方品牌真 SVG、高清真人肖像与实拍视频。
4. **高清短句配音 + 必亲耳复听 + 必 16 帧质检**：
   - 统一用 `IndexTTS 2.5 CPU`（`scripts/build_audio_indextts25.py`，默认 `durationFactor=1.04`, `temperature=0.50`, `topP=0.65`, `topK=15`, 3.6kHz 人声明亮润色, `-26 dB` 轻底乐），**单块严格控制在 24～42 字（1～2 句短句）**，防吞字粘连；
   - 配音后**必须用 `read_file` 亲耳复听整轨 WAV**，0 误读/0 吞字后才准渲染；渲染后**必须抽 16 帧拼图并用 `read_file` 亲眼核验封面与正片**，0 黑帧/0 裁边/0 压字才准交付。
5. **抖音 CLI 与外链合规隔离**：
   - 本账号抖音 Open CLI 凭据独立隔离在 `<WORKSPACE>/.private/douyin-open-cli-auth`，**一律通过 `& '<WORKSPACE>\tools\douyin-xingling.cmd' <子命令>` 调用**，严禁裸跑全局 `douyin-open-cli` 串号，严禁向用户输出任何 token/secret/open_id；
   - 抖音发布文案：简短不啰嗦，**≤5 个 `#` 话题，永不带 `#星零AI小课堂`**，零违规外链，配 1 条高互动站队置顶评论。

---

## 二、标准接单 6 步流水线

1. **选题核查与润色（等用户确认）**：
   - 查事实（优先用近 8～12 小时强热点或大众 1 秒看懂的 AI 奇观/实测），输出润色后口播稿（约 260～340 字 / 55～65 秒），同步翻看 [DECK_底牌库.md](`<WORKSPACE>/styles/DECK_底牌库.md`) 确认开场不与近 3 期撞车。
2. **真素材采集（视频优先 + 英文页原位中文化）**：
   - 优先抓官网无水印产品演示视频（H.264、静音、`faststart`）与高清人物/推文/实拍图；
   - 抓英文官网/文档/价格表/免责页一律启用 `scripts/web_capture.py --localize map.json` 原位无损中文化后再截 2× 高清图（详看 [配音与抓图手册](./references/audio_and_capture_runbook.md)）；
   - 品牌真 SVG 与 3D 图标先查 [VISUAL_ASSETS_素材库索引.md](`<WORKSPACE>/styles/VISUAL_ASSETS_素材库索引.md`)（本地 `4,392` 件离线库）。
3. **短句脚本配音与对齐**：
   - 在 `scripts/epXX_script.json` 写 10～12 条短句块（每块 24～42 字，生僻英文品牌在 `tts` 栏写自然中文音译如 `格洛克`/`麦塔`/`罗宾汉`，画面和字幕保持原英文 `Grok`/`Meta`/`Robinhood`）；
   - 跑 `build_audio_indextts25.py` + `align_epXX.py` 生成 8～14 字短句字幕与动作 `cues`，**亲耳听审 WAV 过关**。
4. **编写 Remotion 正片与 3:4 封面**：
   - 参考最新黄金样板 [Ep19GrokAutoTrade.tsx](`<WORKSPACE>/studio/src/ep19/Ep19GrokAutoTrade.tsx`) 与 [Ep19GrokAutoTradeCover.tsx](`<WORKSPACE>/studio/src/ep19/Ep19GrokAutoTradeCover.tsx`)，在 `studio/src/Root.tsx` 注册新组合，跑 `.\node_modules\.bin\tsc.cmd --noEmit` 确保 0 报错。
5. **渲染与双轨视觉质检**：
   - 渲染 3:4 封面 PNG 与 `1080×1440` H.264 MP4（`--crf=18 --concurrency=6`）输出至 `<WORKSPACE>\output\`；
   - 用内置 FFmpeg 抽 16 帧 QA 拼图，用 `read_file` 同时核验**封面 + 16 帧正片**（检查视频时长是否够长防黑帧、截图有无英文残留或裁边、字幕是否离下模块 ≥60px）。
6. **登记底牌库与交付**：
   - 登记本期到 [DECK_底牌库.md](`<WORKSPACE>/styles/DECK_底牌库.md`)，交付带 `file:///` 可点击链接的成片、封面、质检图 + 可直接复制的抖音发布包（15 字短标题 + 短正文 + ≤5 话题 + 置顶互动评论）。

---

## 三、按需查阅手册（省 Token 渐进加载）

- **视觉排版、动效与 3:4 封面规范**：[references/visual_and_cover_spec.md](./references/visual_and_cover_spec.md)
- **配音、原位中文抓图、渲染与抖音 CLI 命令手册**：[references/audio_and_capture_runbook.md](./references/audio_and_capture_runbook.md)
- **19 期高频避坑清单（防重踩旧坑）**：[references/handover_pitfalls.md](./references/handover_pitfalls.md)
- **项目级完整制度**：[PROJECT_RULES.md](`<WORKSPACE>/PROJECT_RULES.md`) ｜ **创意防重底牌库**：[DECK_底牌库.md](`<WORKSPACE>/styles/DECK_底牌库.md`)

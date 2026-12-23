# 前 19 期血泪避坑清单（新 Agent 交接必读）

1. **短视频素材比场景短导致后半段变黑屏**
   - 教训（EP19 S3）：6 秒的 `rh_agent_build_hd.mp4` 放进 9.8 秒的场景，第 6 秒后直接黑屏。
   - 解法：放 `<OffthreadVideo>` 前先 `ffprobe`/计算时长；若原片短于容器时长，使用 `playbackRate={0.55~0.7}` 慢放铺满，或用 Remotion `<Loop durationInFrames={...}>` 循环。
2. **Remotion `<Sequence>` 包裹 `<OffthreadVideo>` 必须显式定位**
   - 任何包裹 `<Sequence><OffthreadVideo .../></Sequence>` 的父容器必须写 `position: 'relative'` 或 `position: 'absolute'`，否则视频会脱离卡片跑到全屏。
3. **长句子一次合成导致 IndexTTS 2.5 吞字、吐字糊**
   - 教训（EP19 v1）：单块塞 56～79 字 + 默认 `temperature=0.8` + `-18 dB` BGM，出现「允许→于是」「最扎心→最佳心」「主账户→主张户」「聊聊→料料」。
   - 解法：单块严格 24～42 字 + `temperature=0.50 / topP=0.65 / topK=15 / durationFactor=1.04` + 3.6kHz 清晰度 EQ + `-26 dB` BGM，合成后必亲耳复听。
4. **切忌把「提高切换频率」做成「又大又丑的粗笨全屏色块」**
   - 教训（EP19 v4）：为了高频切镜丢掉了纯白苹果上下双模块，塞进 150px 粗字、大棕/大黄/大红纯色块和 Windows 复古系统 Emoji（`🏦🔒⚡⚠️💀`），观感暴跌。
   - 解法：**保持纯白苹果上下双模块 + `lucide-react` 矢量图标**，在上下模块内每 ~2 秒平滑演进/切换真实视频、高清人物、网页特写与苹果玻璃卡。
5. **英文网页原位中文化后漏掉 H1 或左侧英文目录栏**
   - 教训（EP19 `rh_support_zh.png`）：正文全翻完了，但顶部 H1 `Trading with your agent` 和左侧英文导航漏翻。
   - 解法：抓完图必用 `read_file` 亲眼核查，有漏翻或多余边栏立刻补规则或 PIL 裁净；放进组件时用 `objectFit: 'contain'` 防放大裁掉左右首尾字。
6. **Windows `.cmd` 脚本严禁出现中文路径字面量**
   - 教训：UTF-8 中文写进 `.cmd` 在 CP936 `cmd.exe` 下会乱码报错。
   - 解法：像 `tools/douyin-xingling.cmd` 一样用纯 ASCII `for %%I in ("%~dp0..") do set "XL_ROOT=%%~fI"` 动态推算路径。
7. **`studio/public/` 定期瘦身提速渲染**
   - Remotion 每次渲染会把整个 `studio/public/` 复制到 `.tmp`；旧期已归档至 `output/` 的大体积原始录屏/WAV 勿长期堆积在 `studio/public/`（保持在 50MB 以内渲染飞快）。
8. **严禁输出长篇方案或重复模板**
   - 用户偏好极简直接沟通（“我只看视频才能知道质量”），文案润色与汇报控制在短清单；每期动工前查 [DECK_底牌库.md](../`<WORKSPACE>/styles/DECK_底牌库.md`) 严守近 3 期开场不撞车。

# 配音、原位中文抓图、渲染与抖音 CLI 命令手册

## 一、核心运行环境速查
- **Python（音频 / NumPy / SoundFile / PIL）**：`<INDEXTTS_ROOT>\.venv\Scripts\python.exe`
- **Python（Playwright 抓图）**：系统默认 `python`
- **Remotion 内置 FFmpeg**：`<WORKSPACE>\studio\node_modules\@remotion\compositor-win32-x64-msvc\ffmpeg.exe`
- **外网代理（抓海外官网 / X / Wikimedia 用）**：`http://127.0.0.1:10808`（国内网站与抖音 CLI 不走代理）
- **Shell 注意**：本机为 Windows PowerShell 5.1，**禁止使用 `&&` / `||`**（用 `;` 并检查 `$LASTEXITCODE`），`.ps1` 受 ExecutionPolicy 限制，包装脚本统一用纯 ASCII `.cmd`。

---

## 二、IndexTTS 2.5 高清短句配音与对齐
1. **配音脚本规范（参考 `scripts/ep19_script.json`）**：
   - `durationFactor: 1.04`, `temperature: 0.50`, `topP: 0.65`, `topK: 15`；
   - **每条 `block` 严格 24～42 字（1～2 句短句）**，整片拆 10～12 块，绝不把 60～80 字塞进单块；
   - 生僻英文在 `tts` 字段用顺口中文音译（如 `Grok → 格洛克`、`Meta → 麦塔`、`Robinhood → 罗宾汉`），画面和字幕仍写原英文。
2. **批量合成（支持 `--only <id>` 局部重配）**：
   ```powershell
   $env:TEMP='<WORKSPACE>\.tmp'; $env:TMP='<WORKSPACE>\.tmp'; $env:CUDA_VISIBLE_DEVICES='-1'
   & '<INDEXTTS_ROOT>\.venv\Scripts\python.exe' '<WORKSPACE>\tools\build_audio_indextts25.py' `
     --script '<WORKSPACE>\scripts\epXX_script.json' --bgm-db -26.0
   ```
   > 引擎已内置 85Hz 高通去闷 + 3.6kHz 人声咬字清晰度 +2.6dB 轻润色 + `-26 dB` 极克制轻电音底乐 + 30fps `envelope` 声波包络导出。
3. **自动对齐 8～14 字短句字幕与动作节点**：
   参照 `scripts/align_ep19.py` 编写并运行 `scripts/align_epXX.py`。
4. **必做亲耳听审**：
   调用 `read_file` 直接听 `studio/public/epXX/epXX_audio_indextts25.wav`，逐字确认 0 误读、0 吞字、0 削波；有瑕疵仅用 `--only <block_id>` 重配。

---

## 三、英文官网原位无损中文化抓图（永久规范）
- 凡用 Playwright 抓取英文官方博客/文档/价格表/免责页，**必须使用独立无头分身（严禁碰用户个人 Chrome 配置）**，并通过 `--localize map.json` 在提取完原始 DOM 后、正式截图前把标题、导语、表头与核心条款原位替换为大白话中文再截 2× 高清图：
  ```powershell
  python '<WORKSPACE>\tools\web_capture.py' --url "<URL>" --out "<OUT_DIR>" --localize "<map.json>"
  ```
- **硬要求**：100% 保留原配色/数字/品牌名/代码；不做双语对照；注入中文字体回退时严格排除图标字体与代码标签（`.material-symbols-outlined`、`.material-icons`、`[class*="icon"]`、`pre`、`code`、`svg`）；截完务必 `read_file` 检查是否漏翻英文 H1 或左侧导航栏。

---

## 四、视频素材预处理（防黑屏 / 防花屏 / 去水印）
- 下载或截取官方视频后，统一转码为 H.264 静音 + `faststart`：
  ```powershell
  & '<WORKSPACE>\studio\node_modules\@remotion\compositor-win32-x64-msvc\ffmpeg.exe' `
    -y -i input.mp4 -an -c:v libx264 -crf 19 -pix_fmt yuv420p -movflags +faststart out_hd.mp4
  ```
- 严禁使用带 `envato`、`mixkit`、平台水印或硬字幕的网图/网片。

---

## 五、Remotion 校验、渲染与 16 帧视觉验收
```powershell
$env:TEMP='<WORKSPACE>\.tmp'; $env:TMP='<WORKSPACE>\.tmp'; $env:NPM_CONFIG_CACHE='<WORKSPACE>\.npm-cache'
Set-Location '<WORKSPACE>\studio'
.\node_modules\.bin\tsc.cmd --noEmit
if ($LASTEXITCODE -eq 0) {
  .\node_modules\.bin\remotion.cmd still EpXXCover "<WORKSPACE>\output\星零EPXX_封面_3x4.png" --frame=0
  .\node_modules\.bin\remotion.cmd render EpXXMain "<WORKSPACE>\output\星零EPXX_标题.mp4" --codec=h264 --crf=18 --concurrency=6
}
```
- **必做 16 帧视觉质检**：用内置 `ffmpeg.exe` 按全片 16 个关键时间点抽帧并拼成 `4×4` 网格图到 `.tmp\epXX_qa_16.jpg`，调用 `read_file` 同时亲眼检查**封面 PNG** 和 **16 帧拼图**。

---

## 六、本账号隔离版抖音 Open CLI
- 二进制位置：`<DOUYIN_CLI_BIN>`
- **唯一合法调用方式**（自动锁定本账号独立认证目录 `<WORKSPACE>/.private/douyin-open-cli-auth`）：
  ```powershell
  & '<WORKSPACE>\tools\douyin-xingling.cmd' auth status
  & '<WORKSPACE>\tools\douyin-xingling.cmd' video list --count 20
  & '<WORKSPACE>\tools\douyin-xingling.cmd' video favorites --count 25
  ```
- 严禁向用户打印原始 JSON / access_token / open_id；查别人作品口播文本会报 `28001007 只能查自己的视频` 属正常接口边界。

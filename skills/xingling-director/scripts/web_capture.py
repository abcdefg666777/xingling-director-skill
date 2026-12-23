r"""
星零AI小课堂 · 本地浏览器真素材一趟抓取器 (tools/web_capture.py)
复用本机已有 Chrome/Edge + Python playwright（零新下浏览器、严禁写 C 盘），
一趟打开目标网页拿齐 5 类真实素材：
  1. screenshot_2x.png      — 2x 超清、无地址栏、去弹窗、已隐私脱敏的真实网页截图
  2. evidence.json          — 页面真实文本、结构化标题/表格与自动提取的真实关键数字（附上下文，严禁编造）
  3. bbox.json              — 重点按钮 / 关键词 / 数据行的精确坐标 (像素 & 归一化 rx/ry/rw/rh，直接喂给 WebEvidenceStage)
  4. preview_bbox_check.jpg — 叠加红框与编号的坐标核验预览图（肉眼 1 秒确认零框歪）
  5. raw_images/ + images_manifest.json — 页面/报告内的官方高清原图（自动挑 srcset 最高清 & 导出大型图表 SVG）
  6. --localize map.json    — 【默认英文页必开】在提取真实原数据之后、截图与测坐标之前，原位无损中文化英文标题/导语/表头/说明，并注入中文字体回退（严禁破坏图标字体与代码块）

安全隔离铁律：
  - 始终通过独立空白无头分身（headless=True，不挂任何个人 Chrome 用户目录）启动本机浏览器，严禁触碰日常个人 Chrome 账号配置。

示例用法：
  python <WORKSPACE>\tools\web_capture.py ^
    --url "https://docs.anthropic.com/en/docs/build-with-claude/prompt-caching" ^
    --out "<WORKSPACE>\.tmp\test_capture" ^
    --localize "<WORKSPACE>\.tmp\localize_map.json" ^
    --target "text:90%" --target "text:5 分钟" --target "selector:h1"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

# 强制所有临时目录锁定在本项目 E 盘 .tmp 下，绝不写 C 盘
PROJECT_ROOT = Path(os.environ.get("XINGLING_WORKSPACE", Path.cwd()))
TMP_ROOT = PROJECT_ROOT / ".tmp"
TMP_ROOT.mkdir(parents=True, exist_ok=True)
os.environ["TEMP"] = str(TMP_ROOT)
os.environ["TMP"] = str(TMP_ROOT)

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

BROWSER_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

DEFAULT_POPUP_HIDE_CSS = """
  [id*="cookie" i], [class*="cookie" i],
  [id*="consent" i], [class*="consent" i],
  [aria-label*="cookie" i], [aria-label*="consent" i],
  .intercom-lightweight-app, #intercom-container,
  [class*="announcement-banner" i], [class*="promo-banner" i] {
    display: none !important;
    visibility: hidden !important;
    opacity: 0 !important;
  }
"""

LOCALIZE_FONT_CSS = """
  html, body,
  h1, h2, h3, h4, h5, h6,
  p, li, td, th, dt, dd, blockquote, figcaption, caption,
  a:not(.material-symbols-outlined):not(.material-symbols-rounded):not(.material-symbols-sharp):not(.material-icons):not(.material-icons-outlined):not(.material-icons-round):not(.google-symbols):not([class*="icon" i]):not([class*="symbol" i]):not([class*="fa-"]),
  span:not(.material-symbols-outlined):not(.material-symbols-rounded):not(.material-symbols-sharp):not(.material-icons):not(.material-icons-outlined):not(.material-icons-round):not(.google-symbols):not([class*="icon" i]):not([class*="symbol" i]):not([class*="fa-"]),
  button:not(.material-symbols-outlined):not(.material-symbols-rounded):not(.material-symbols-sharp):not(.material-icons):not(.google-symbols):not([class*="icon" i]):not([class*="symbol" i]),
  label:not([class*="icon" i]):not([class*="symbol" i]) {
    font-family: "Noto Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  }
  .material-symbols-outlined,
  .material-symbols-rounded,
  .material-symbols-sharp,
  .material-icons,
  .material-icons-outlined,
  .material-icons-round,
  .material-icons-two-tone,
  .google-symbols,
  [class*="icon" i],
  [class*="symbol" i],
  pre, code, kbd, samp, svg, svg * {
    font-synthesis: none;
  }
"""

JS_LOCALIZE_DOM = r"""
(payload) => {
  const replaceMap = payload.replaceMap || {};
  const selectorMap = payload.selectorMap || {};

  const ICON_CODE_SELECTOR = [
    '.material-symbols-outlined',
    '.material-symbols-rounded',
    '.material-symbols-sharp',
    '.material-icons',
    '.material-icons-outlined',
    '.material-icons-round',
    '.material-icons-two-tone',
    '.google-symbols',
    '[class*="icon" i]',
    '[class*="symbol" i]',
    '[class*="fa-"]',
    '.fa', '.fas', '.far', '.fab',
    'pre', 'code', 'kbd', 'samp', 'var', 'svg'
  ].join(', ');

  const ICON_FONT_RE = /material|icon|symbol|awesome|glyph|icomoon|codicon|octicon|feather|lucide|mono|consolas|courier|menlo|fira\s*code|jetbrains/i;
  const ZH_FALLBACK = '"Noto Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", sans-serif';

  const isExcludedEl = (el) => {
    if (!el || el.nodeType !== 1) return true;
    const tag = el.tagName;
    if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'PRE', 'CODE', 'KBD', 'SAMP', 'VAR', 'SVG', 'PATH', 'I'].includes(tag)) return true;
    if (el.closest && el.closest(ICON_CODE_SELECTOR)) return true;
    try {
      const ff = window.getComputedStyle(el).fontFamily || '';
      if (ICON_FONT_RE.test(ff)) return true;
    } catch (e) {}
    return false;
  };

  const applySafeZhFont = (el) => {
    if (!el || isExcludedEl(el)) return;
    try {
      const cur = window.getComputedStyle(el).fontFamily || '';
      if (!cur || ICON_FONT_RE.test(cur)) return;
      if (!/Noto Sans SC|Microsoft YaHei|PingFang SC/i.test(cur)) {
        el.style.fontFamily = `${cur}, ${ZH_FALLBACK}`;
      }
    } catch (e) {}
  };

  const normText = (s) => (s || '')
    .replace(/\u00a0/g, ' ')
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/[\u201c\u201d]/g, '"')
    .replace(/\s+/g, ' ');

  let replacedCount = 0;

  // 1. 先处理显式 selector 精确替换（如特定标题/导语）
  for (const [sel, zhText] of Object.entries(selectorMap)) {
    if (typeof zhText !== 'string') continue;
    try {
      document.querySelectorAll(sel).forEach((el) => {
        if (isExcludedEl(el)) return;
        el.textContent = zhText;
        applySafeZhFont(el);
        replacedCount++;
      });
    } catch (e) {}
  }

  // 2. 按 key 长度降序准备映射表，防止短词误截长句
  const entries = Object.entries(replaceMap)
    .filter(([k, v]) => typeof k === 'string' && typeof v === 'string' && k.trim().length > 0)
    .sort((a, b) => b[0].length - a[0].length)
    .map(([k, v]) => ({ raw: k, norm: normText(k).trim(), val: v }));

  if (entries.length === 0) {
    return { replacedCount, matchedKeys: [] };
  }

  const matchedKeys = new Set();

  // 3. 安全遍历文本节点原位替换（严格跳过图标字体与代码块）
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const textNodes = [];
  let node;
  while ((node = walker.nextNode())) {
    const parent = node.parentElement;
    if (!parent || isExcludedEl(parent)) continue;
    if ((node.nodeValue || '').trim().length === 0) continue;
    textNodes.push(node);
  }

  for (const tNode of textNodes) {
    const orig = tNode.nodeValue || '';
    const leadWs = (orig.match(/^\s*/) || [''])[0];
    const trailWs = (orig.match(/\s*$/) || [''])[0];
    let cur = normText(orig).trim();
    let changed = false;

    for (const item of entries) {
      if (cur === item.norm) {
        cur = item.val;
        changed = true;
        matchedKeys.add(item.raw);
        break;
      }
      if (item.norm.length >= 2 && cur.includes(item.norm)) {
        cur = cur.split(item.norm).join(item.val);
        changed = true;
        matchedKeys.add(item.raw);
      }
    }

    if (changed) {
      tNode.nodeValue = `${leadWs}${cur}${trailWs}`;
      applySafeZhFont(tNode.parentElement);
      replacedCount++;
    }
  }

  // 4. 兜底：处理被内联 span/strong 拆碎的整句标题、段落与表头（仅当整块纯文本精确命中且不含图标/代码块）
  const blockEls = document.querySelectorAll('h1, h2, h3, h4, p, li, th, td, figcaption, blockquote');
  for (const el of blockEls) {
    if (isExcludedEl(el)) continue;
    if (el.querySelector && el.querySelector(ICON_CODE_SELECTOR)) continue;
    const blockNorm = normText(el.innerText || '').trim();
    if (!blockNorm) continue;
    for (const item of entries) {
      if (blockNorm === item.norm && !matchedKeys.has(item.raw)) {
        el.textContent = item.val;
        applySafeZhFont(el);
        matchedKeys.add(item.raw);
        replacedCount++;
        break;
      }
    }
  }

  return { replacedCount, matchedKeys: Array.from(matchedKeys) };
}
"""

JS_REDACT_PRIVACY = r"""
(extraSelectors) => {
  const emailRe = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g;
  const phoneRe = /(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)/g;
  const tokenRe = /\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|AIza[A-Za-z0-9_-]{20,})\b/g;

  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  let redactedCount = 0;
  while ((node = walker.nextNode())) {
    const parentTag = node.parentElement ? node.parentElement.tagName : '';
    if (['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(parentTag)) continue;
    const orig = node.nodeValue || '';
    let next = orig
      .replace(emailRe, '[已脱敏邮箱]')
      .replace(phoneRe, '[已脱敏号码]')
      .replace(tokenRe, '[已脱敏密钥]');
    if (next !== orig) {
      node.nodeValue = next;
      redactedCount++;
    }
  }

  for (const sel of extraSelectors || []) {
    try {
      document.querySelectorAll(sel).forEach((el) => {
        el.style.filter = 'blur(8px)';
        el.style.userSelect = 'none';
        redactedCount++;
      });
    } catch (e) {}
  }
  return redactedCount;
}
"""

JS_EXTRACT_EVIDENCE = r"""
() => {
  const title = document.title || '';
  const headings = Array.from(document.querySelectorAll('h1, h2, h3'))
    .map((el) => ({ tag: el.tagName, text: (el.innerText || '').trim() }))
    .filter((x) => x.text.length > 0)
    .slice(0, 40);

  const tables = Array.from(document.querySelectorAll('table')).slice(0, 8).map((tbl) => {
    const rows = Array.from(tbl.querySelectorAll('tr')).slice(0, 20).map((tr) =>
      Array.from(tr.querySelectorAll('th, td')).map((td) => (td.innerText || '').trim())
    );
    return rows.filter((r) => r.some((c) => c.length > 0));
  }).filter((t) => t.length > 0);

  // 抓取正文段落并提取带真实数字/百分比/价格/时长/倍数的证据句
  const blocks = Array.from(document.querySelectorAll('main p, article p, main li, article li, p, li'))
    .map((el) => (el.innerText || '').replace(/\s+/g, ' ').trim())
    .filter((t) => t.length >= 12 && t.length <= 420);
  const uniqueBlocks = Array.from(new Set(blocks)).slice(0, 120);

  const numRe = /(?:\$|€|£|¥)?\d+(?:[.,]\d+)?(?:\s?(?:%|x|倍|ms|s|min|minutes?|hours?|days?|GB|TB|MB|K|M|B|万|亿|美元|元|tokens?|fps|FPS))/i;
  const numericFacts = [];
  for (const b of uniqueBlocks) {
    const matches = b.match(new RegExp(numRe.source, 'gi'));
    if (matches && matches.length > 0) {
      numericFacts.push({ numbers: Array.from(new Set(matches)), context: b });
    }
    if (numericFacts.length >= 40) break;
  }

  return { title, headings, tables, numericFacts, sampleParagraphs: uniqueBlocks.slice(0, 25) };
}
"""

JS_FIND_TEXT_RECT = r"""
(queryText) => {
  const q = queryText.trim();
  const qLower = q.toLowerCase();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    const el = node.parentElement;
    if (!el) continue;
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') continue;
    const tag = el.tagName;
    if (['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(tag)) continue;

    const txt = node.nodeValue || '';
    const idx = txt.toLowerCase().indexOf(qLower);
    if (idx !== -1) {
      const range = document.createRange();
      range.setStart(node, idx);
      range.setEnd(node, Math.min(txt.length, idx + q.length));
      const rect = range.getBoundingClientRect();
      if (rect.width > 2 && rect.height > 2) {
        return {
          x: rect.left,
          y: rect.top,
          width: rect.width,
          height: rect.height,
          matchedText: txt.slice(idx, idx + q.length),
          tag: tag,
        };
      }
    }
  }
  return null;
}
"""

JS_COLLECT_IMAGES = r"""
() => {
  const imgs = [];
  const seen = new Set();
  for (const img of document.querySelectorAll('img')) {
    const rect = img.getBoundingClientRect();
    const nw = img.naturalWidth || Math.round(rect.width);
    const nh = img.naturalHeight || Math.round(rect.height);
    if (Math.max(nw, rect.width) < 180 || Math.max(nh, rect.height) < 100) continue;

    // 优先从 srcset 取最高清 URL
    let bestUrl = img.currentSrc || img.src || '';
    if (img.srcset) {
      const parts = img.srcset.split(',').map((p) => p.trim()).filter(Boolean);
      let maxScore = -1;
      for (const p of parts) {
        const segs = p.split(/\s+/);
        const u = segs[0];
        const desc = segs[1] || '1x';
        const score = parseFloat(desc) || 1;
        if (score >= maxScore && u) {
          maxScore = score;
          bestUrl = u;
        }
      }
    }
    if (!bestUrl || bestUrl.startsWith('data:image/gif') || seen.has(bestUrl)) continue;
    seen.add(bestUrl);
    imgs.push({
      url: new URL(bestUrl, window.location.href).href,
      alt: (img.alt || '').trim(),
      naturalWidth: nw,
      naturalHeight: nh,
      displayWidth: Math.round(rect.width),
      displayHeight: Math.round(rect.height),
    });
  }

  // 同时抓取独立大尺寸图表 SVG（过滤掉小图标）
  const svgs = [];
  let svgIdx = 0;
  for (const svg of document.querySelectorAll('main svg, article svg, figure svg')) {
    const rect = svg.getBoundingClientRect();
    if (rect.width < 260 || rect.height < 140) continue;
    svgIdx++;
    const cloned = svg.cloneNode(true);
    cloned.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    if (!cloned.getAttribute('width')) cloned.setAttribute('width', String(Math.round(rect.width)));
    if (!cloned.getAttribute('height')) cloned.setAttribute('height', String(Math.round(rect.height)));
    svgs.push({
      id: `diagram_svg_${svgIdx}`,
      width: Math.round(rect.width),
      height: Math.round(rect.height),
      outerHTML: cloned.outerHTML,
    });
    if (svgs.length >= 10) break;
  }

  return { imgs, svgs };
}
"""


def find_local_browser() -> str:
    for p in BROWSER_CANDIDATES:
        if Path(p).exists():
            return p
    raise FileNotFoundError("未找到本机 Chrome 或 Edge，请检查浏览器安装路径。")


def download_image(url: str, out_dir: Path, idx: int, referer: str) -> dict[str, Any] | None:
    try:
        if url.startswith("data:"):
            return None
        parsed = urllib.parse.urlparse(url)
        ext = Path(parsed.path).suffix.lower()
        if ext not in (".png", ".jpg", ".jpeg", ".webp", ".svg", ".avif"):
            ext = ".png"
        h = hashlib.md5(url.encode("utf-8")).hexdigest()[:8]
        fname = f"img_{idx:02d}_{h}{ext}"
        dest = out_dir / fname
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
                "Referer": referer,
            },
        )
        with urllib.request.urlopen(req, timeout=18) as resp:
            data = resp.read()
        if len(data) < 2048:
            return None
        dest.write_bytes(data)
        size = None
        if ext != ".svg":
            try:
                with Image.open(dest) as im:
                    size = [im.width, im.height]
            except Exception:
                pass
        return {"file": fname, "bytes": len(data), "size": size, "source_url": url}
    except Exception as exc:
        return {"error": str(exc), "source_url": url}


def draw_bbox_preview(shot_path: Path, bboxes: list[dict[str, Any]], out_path: Path) -> None:
    im = Image.open(shot_path).convert("RGB")
    draw = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 28)
    except Exception:
        font = ImageFont.load_default()

    for idx, b in enumerate(bboxes, 1):
        if not b.get("found"):
            continue
        px = b["pixel_bbox"]
        x0, y0, x1, y1 = px["x"], px["y"], px["x"] + px["w"], px["y"] + px["h"]
        draw.rectangle([x0 - 6, y0 - 6, x1 + 6, y1 + 6], outline=(220, 45, 40), width=5)
        lbl = f"#{idx} {b['query'][:24]}"
        draw.rectangle([x0 - 6, max(0, y0 - 44), x0 + max(180, len(lbl) * 18), max(34, y0 - 6)], fill=(220, 45, 40))
        draw.text((x0, max(2, y0 - 40)), lbl, fill=(255, 255, 255), font=font)

    # 压一份适合快速肉眼复核的 JPG
    if im.width > 1920:
        nh = int(im.height * (1920 / im.width))
        im = im.resize((1920, nh), Image.Resampling.LANCZOS)
    im.save(out_path, quality=90)


def load_localize_payload(localize_path: Path) -> dict[str, Any]:
    raw = json.loads(localize_path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError(f"localize 映射表必须为 JSON 对象: {localize_path}")
    # 同时支持扁平字典 {"English": "中文"} 与结构化 {"replace": {...}, "selectors": {...}}
    if "replace" in raw or "selectors" in raw:
        replace_map = raw.get("replace", {}) if isinstance(raw.get("replace"), dict) else {}
        selector_map = raw.get("selectors", {}) if isinstance(raw.get("selectors"), dict) else {}
        for k, v in raw.items():
            if k not in ("replace", "selectors", "_comment", "comment") and isinstance(v, str):
                replace_map[k] = v
    else:
        replace_map = {k: v for k, v in raw.items() if isinstance(v, str) and not k.startswith("_")}
        selector_map = {}
    return {"replaceMap": replace_map, "selectorMap": selector_map}


def capture_page(
    url: str,
    out_dir: Path,
    targets: list[str],
    hide_selectors: list[str],
    redact_selectors: list[str],
    localize_path: Path | None = None,
    clip_selector: str | None = None,
    scroll_to: str | None = None,
    viewport_w: int = 1440,
    viewport_h: int = 900,
    dpr: int = 2,
    full_page: bool = False,
    wait_ms: int = 2200,
    fetch_images: bool = True,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_img_dir = out_dir / "raw_images"
    if fetch_images:
        raw_img_dir.mkdir(parents=True, exist_ok=True)

    browser_exe = find_local_browser()
    print(f"[web_capture] Using local browser: {browser_exe}")
    print(f"[web_capture] Navigating to: {url}")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=browser_exe,
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-gpu-sandbox",
                "--font-render-hinting=none",
            ],
        )
        context = browser.new_context(
            viewport={"width": viewport_w, "height": viewport_h},
            device_scale_factor=dpr,
            locale="zh-CN",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        )
        page = context.new_page()
        page.set_default_timeout(35000)
        page.goto(url, wait_until="domcontentloaded", timeout=35000)
        try:
            page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            pass
        page.wait_for_timeout(wait_ms)

        # 1. 自动关闭/隐藏常见弹窗与自定义噪音元素
        extra_hide_css = "\n".join(f"{sel} {{ display: none !important; }}" for sel in hide_selectors)
        page.add_style_tag(content=DEFAULT_POPUP_HIDE_CSS + "\n" + extra_hide_css)

        # 尝试点击常见 Cookie/弹窗关闭按钮
        for btn_txt in ("Accept", "Accept all", "Reject all", "Close", "Got it", "同意", "知道了", "关闭"):
            try:
                loc = page.get_by_role("button", name=btn_txt, exact=True).first
                if loc.is_visible(timeout=300):
                    loc.click(timeout=500)
                    page.wait_for_timeout(200)
                    break
            except Exception:
                pass

        # 2. 隐私敏感信息自动脱敏
        redacted_n = page.evaluate(JS_REDACT_PRIVACY, redact_selectors)

        # 3. 先提取真实原始英文 DOM 数据、表格与数字证据（确保 evidence.json 100% 留存真实原貌）
        evidence = page.evaluate(JS_EXTRACT_EVIDENCE)
        evidence["captured_at"] = datetime.now().isoformat(timespec="seconds")
        evidence["viewport"] = {"width": viewport_w, "height": viewport_h, "dpr": dpr}
        evidence["redacted_count"] = redacted_n

        # 4. 【原位无损中文化】在提取真实数据之后、正式滚动/截图/测坐标之前执行 DOM 替换
        localized_info: dict[str, Any] = {"enabled": False, "replacedCount": 0, "matchedKeys": []}
        if localize_path is not None:
            loc_payload = load_localize_payload(localize_path)
            page.add_style_tag(content=LOCALIZE_FONT_CSS)
            loc_res = page.evaluate(JS_LOCALIZE_DOM, loc_payload)
            page.wait_for_timeout(350)
            localized_info = {
                "enabled": True,
                "mapFile": str(localize_path),
                "replacedCount": int(loc_res.get("replacedCount", 0)),
                "matchedKeysCount": len(loc_res.get("matchedKeys", [])),
                "totalKeys": len(loc_payload["replaceMap"]) + len(loc_payload["selectorMap"]),
            }
            print(
                f"[web_capture] Localized DOM in-place: {localized_info['replacedCount']} nodes "
                f"({localized_info['matchedKeysCount']}/{localized_info['totalKeys']} keys)"
            )
        evidence["localization"] = localized_info

        # 5. 如指定了滚动锚点，滚到可视区舒服的位置（靠上 22% 留呼吸感）
        if scroll_to:
            if scroll_to.startswith("text:"):
                q = scroll_to[5:]
                try:
                    loc = page.get_by_text(q, exact=False).first
                    loc.scroll_into_view_if_needed(timeout=3000)
                    page.evaluate("window.scrollBy(0, -140)")
                    page.wait_for_timeout(400)
                except Exception:
                    pass
            else:
                sel = scroll_to[9:] if scroll_to.startswith("selector:") else scroll_to
                try:
                    loc = page.locator(sel).first
                    loc.scroll_into_view_if_needed(timeout=3000)
                    page.evaluate("window.scrollBy(0, -120)")
                    page.wait_for_timeout(400)
                except Exception:
                    pass

        # 6. 确定截图裁切区域（无地址栏）
        clip_box = None
        if clip_selector:
            loc = page.locator(clip_selector).first
            box = loc.bounding_box()
            if box:
                clip_box = {
                    "x": max(0.0, box["x"]),
                    "y": max(0.0, box["y"]),
                    "width": min(float(viewport_w) - max(0.0, box["x"]), box["width"]),
                    "height": min(float(viewport_h) - max(0.0, box["y"]), box["height"]),
                }

        shot_path = out_dir / "screenshot_2x.png"
        if clip_box:
            page.screenshot(path=str(shot_path), clip=clip_box)
            origin_x, origin_y = clip_box["x"], clip_box["y"]
            cap_w, cap_h = clip_box["width"], clip_box["height"]
        else:
            page.screenshot(path=str(shot_path), full_page=full_page)
            origin_x, origin_y = 0.0, 0.0
            with Image.open(shot_path) as im:
                cap_w, cap_h = im.width / dpr, im.height / dpr

        # 6. 精确测量重点按钮 / 关键句 / 数据的 bbox（像素坐标 + 归一化坐标）
        scroll_offset = page.evaluate("() => ({ x: window.scrollX, y: window.scrollY })")
        bboxes: list[dict[str, Any]] = []
        for raw_t in targets:
            entry: dict[str, Any] = {"query": raw_t, "found": False}
            rect = None
            if raw_t.startswith("text:"):
                q = raw_t[5:]
                rect = page.evaluate(JS_FIND_TEXT_RECT, q)
                if rect:
                    entry["matched_text"] = rect.get("matchedText", q)
                    entry["tag"] = rect.get("tag", "")
            else:
                sel = raw_t[9:] if raw_t.startswith("selector:") else raw_t
                try:
                    loc = page.locator(sel).first
                    b = loc.bounding_box(timeout=2000)
                    if b:
                        rect = b
                        entry["matched_text"] = (loc.inner_text(timeout=1000) or "").strip()[:120]
                except Exception:
                    rect = None

            if rect:
                # full_page 模式加回页面滚动偏移；viewport 模式直接相对视口
                rx_css = rect["x"] + (scroll_offset["x"] if full_page else 0) - origin_x
                ry_css = rect["y"] + (scroll_offset["y"] if full_page else 0) - origin_y
                rw_css = rect["width"]
                rh_css = rect["height"]
                entry["found"] = True
                entry["css_bbox"] = {
                    "x": round(rx_css, 1),
                    "y": round(ry_css, 1),
                    "w": round(rw_css, 1),
                    "h": round(rh_css, 1),
                }
                entry["pixel_bbox"] = {
                    "x": int(round(rx_css * dpr)),
                    "y": int(round(ry_css * dpr)),
                    "w": int(round(rw_css * dpr)),
                    "h": int(round(rh_css * dpr)),
                }
                entry["normalized"] = {
                    "rx": round(rx_css / max(cap_w, 1), 5),
                    "ry": round(ry_css / max(cap_h, 1), 5),
                    "rw": round(rw_css / max(cap_w, 1), 5),
                    "rh": round(rh_css / max(cap_h, 1), 5),
                }
                entry["in_viewport"] = (
                    0 <= rx_css <= cap_w and 0 <= ry_css <= cap_h
                    and (rx_css + rw_css) >= 0 and (ry_css + rh_css) >= 0
                )
            bboxes.append(entry)

        # 7. 一并抓取页面/报告中的官方高清原图 & 大型矢量图表
        images_manifest: dict[str, Any] = {"downloaded": [], "svgs": []}
        if fetch_images:
            media = page.evaluate(JS_COLLECT_IMAGES)
            for idx, item in enumerate(media.get("imgs", [])[:15], 1):
                res = download_image(item["url"], raw_img_dir, idx, referer=url)
                if res:
                    res["alt"] = item.get("alt", "")
                    res["natural_reported"] = [item.get("naturalWidth"), item.get("naturalHeight")]
                    images_manifest["downloaded"].append(res)
            for item in media.get("svgs", []):
                svg_file = raw_img_dir / f"{item['id']}.svg"
                svg_file.write_text(item["outerHTML"], encoding="utf-8")
                images_manifest["svgs"].append({
                    "file": svg_file.name,
                    "width": item["width"],
                    "height": item["height"],
                })
            # 若抓到大型 SVG 图表，同步在浏览器里截一份 2x 高清 PNG 原图备用
            try:
                svg_locs = page.locator("main svg, article svg, figure svg")
                svg_saved = 0
                for si in range(min(svg_locs.count(), 12)):
                    sloc = svg_locs.nth(si)
                    sb = sloc.bounding_box()
                    if sb and sb["width"] >= 260 and sb["height"] >= 140:
                        svg_saved += 1
                        png_file = raw_img_dir / f"diagram_svg_{svg_saved}_2x.png"
                        sloc.screenshot(path=str(png_file))
                        if svg_saved <= len(images_manifest["svgs"]):
                            images_manifest["svgs"][svg_saved - 1]["png_2x"] = png_file.name
                        if svg_saved >= 10:
                            break
            except Exception:
                pass

        browser.close()

    # 写出全部结构化文件与坐标校对图
    with Image.open(shot_path) as im:
        shot_size = [im.width, im.height]

    bbox_payload = {
        "screenshot": shot_path.name,
        "pixel_size": shot_size,
        "dpr": dpr,
        "targets": bboxes,
    }
    (out_dir / "evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "bbox.json").write_text(json.dumps(bbox_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if fetch_images:
        (out_dir / "images_manifest.json").write_text(
            json.dumps(images_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    preview_path = out_dir / "preview_bbox_check.jpg"
    draw_bbox_preview(shot_path, bboxes, preview_path)

    summary = {
        "out_dir": str(out_dir),
        "screenshot": str(shot_path),
        "screenshot_size": shot_size,
        "preview_bbox_check": str(preview_path),
        "numeric_facts_found": len(evidence.get("numericFacts", [])),
        "tables_found": len(evidence.get("tables", [])),
        "targets_matched": f"{sum(1 for b in bboxes if b['found'])}/{len(bboxes)}",
        "official_images_saved": sum(1 for x in images_manifest["downloaded"] if "file" in x),
        "official_svgs_saved": len(images_manifest["svgs"]),
        "redacted_count": redacted_n,
        "localized": localized_info["enabled"],
        "localized_nodes": localized_info["replacedCount"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="星零AI小课堂 · 本地浏览器真素材一趟抓取器")
    parser.add_argument("--url", required=True, help="目标网页 URL")
    parser.add_argument("--out", required=True, help="输出目录（必须位于 E:\\星零AI小课堂 下）")
    parser.add_argument("--target", action="append", default=[], help="定位目标（支持 text:关键词 或 selector:CSS选择器，可多次传入）")
    parser.add_argument("--hide-selector", action="append", default=[], help="截图前需要隐藏的干扰元素 CSS 选择器")
    parser.add_argument("--redact-selector", action="append", default=[], help="需要打码脱敏的隐私元素 CSS 选择器")
    parser.add_argument("--localize", default=None, help="原位无损中文化 JSON 映射表路径（在提取真实原数据之后、截图与测坐标之前执行）")
    parser.add_argument("--clip-selector", default=None, help="仅截取指定容器区域（CSS 选择器）")
    parser.add_argument("--scroll-to", default=None, help="截图前先滚到指定元素（text:... 或 selector:...）")
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--dpr", type=int, default=2)
    parser.add_argument("--full-page", action="store_true")
    parser.add_argument("--wait-ms", type=int, default=2200)
    parser.add_argument("--no-images", action="store_true", help="跳过下载页面内官方原图")
    args = parser.parse_args()

    out_path = Path(args.out).resolve()
    if not str(out_path).lower().startswith(str(PROJECT_ROOT).lower()):
        print(f"ERROR: 输出目录必须锁定在 {PROJECT_ROOT} 内！当前为 {out_path}", file=sys.stderr)
        sys.exit(2)

    localize_path = None
    if args.localize:
        localize_path = Path(args.localize).resolve()
        if not localize_path.is_file():
            print(f"ERROR: 找不到中文化映射表文件: {localize_path}", file=sys.stderr)
            sys.exit(2)

    capture_page(
        url=args.url,
        out_dir=out_path,
        targets=args.target,
        hide_selectors=args.hide_selector,
        redact_selectors=args.redact_selector,
        localize_path=localize_path,
        clip_selector=args.clip_selector,
        scroll_to=args.scroll_to,
        viewport_w=args.width,
        viewport_h=args.height,
        dpr=args.dpr,
        full_page=args.full_page,
        wait_ms=args.wait_ms,
        fetch_images=not args.no_images,
    )


if __name__ == "__main__":
    main()

r"""
星零AI小课堂 · V5 苹果质感物理拟音库合成器 (tools/generate_apple_sfx.py)
专为纯白苹果极简动效设计，拒绝刺耳 8-bit 电子音，全部生成 24kHz PCM16 清脆物理质感拟音：
  - apple_pop.wav        : 玻璃水滴弹性弹出（卡片/标签出现）
  - apple_whoosh.wav     : 丝滑空气推镜/拉远呼啸（Macro Zoom / Camera Pan）
  - apple_tick.wav       : Apple Watch 表冠极短机械刻度声（金额跳数/账单瀑布）
  - apple_flip.wav       : 3D 物理卡片翻转气声 + 清脆落位
  - apple_slam.wav       : 低频沉稳盖章落锤（红章/警告砸屏）
  - apple_switch.wav     : iOS 拨动开关清脆嗒声
  - apple_chime_rise.wav : 极轻现代玻璃双音高亮揭示（实证/节点点亮）
  - apple_slash.wav      : 干脆红线划价笔刷声
"""
import math
from pathlib import Path
import numpy as np
import soundfile as sf

import os
SFX_DIR = Path(os.environ.get("XINGLING_SFX_DIR", Path.cwd() / "assets" / "sfx"))
SFX_DIR.mkdir(parents=True, exist_ok=True)
SR = 24000


def save_wav(name: str, data: np.ndarray, peak_target: float = 0.88):
    arr = np.asarray(data, dtype=np.float32)
    peak = float(np.max(np.abs(arr))) + 1e-8
    arr = arr * (peak_target / peak)
    sf.write(str(SFX_DIR / f"{name}.wav"), arr, SR, subtype="PCM_16")
    print(f"  [SFX] {name}.wav ({len(arr)/SR*1000:.0f} ms)")


def make_pink_noise(n: int, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    white = rng.standard_normal(n).astype(np.float32)
    fft = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    scale = 1.0 / np.maximum(freqs, 40.0) ** 0.55
    pink = np.fft.irfft(fft * scale, n=n).astype(np.float32)
    return pink / (np.max(np.abs(pink)) + 1e-8)


def bandpass_fft(x: np.ndarray, f_lo: float, f_hi: float) -> np.ndarray:
    fft = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1.0 / SR)
    mask = np.exp(-0.5 * ((np.maximum(0.0, f_lo - freqs)) / max(20.0, f_lo * 0.35)) ** 2) * np.exp(
        -0.5 * ((np.maximum(0.0, freqs - f_hi)) / max(40.0, f_hi * 0.35)) ** 2
    )
    return np.fft.irfft(fft * mask, n=len(x)).astype(np.float32)


def gen_apple_pop():
    dur = 0.085
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    # 丝滑向上扫频气泡音 + 轻柔泛音
    freq = 420.0 + 460.0 * (1.0 - np.exp(-t * 48.0))
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    env = (1.0 - np.exp(-t * 380.0)) * np.exp(-t * 46.0)
    sig = (np.sin(phase) + 0.25 * np.sin(2.0 * phase + 0.4)) * env
    save_wav("apple_pop", sig)


def gen_apple_tick():
    dur = 0.032
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    # 表冠极短瞬态机械刻度
    body = np.sin(2.0 * np.pi * (1650.0 - 650.0 * t / dur) * t) * np.exp(-t * 175.0)
    click = bandpass_fft(make_pink_noise(len(t), 11), 2200, 6500) * np.exp(-t * 280.0) * 0.45
    save_wav("apple_tick", body + click)


def gen_apple_whoosh():
    dur = 0.28
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    noise = make_pink_noise(n, 77)
    # 分段动态扫频空气感：柔和低中频进 -> 亮气口中段 -> 柔落
    lo = bandpass_fft(noise, 180, 720)
    mid = bandpass_fft(noise, 650, 2100)
    hi = bandpass_fft(noise, 1800, 4200)
    env_lo = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.3
    env_mid = np.exp(-0.5 * ((t - dur * 0.48) / (dur * 0.19)) ** 2)
    env_hi = np.exp(-0.5 * ((t - dur * 0.56) / (dur * 0.12)) ** 2)
    # 叠加一点柔和低频风压增加电影感
    sub = np.sin(2.0 * np.pi * (95.0 + 55.0 * np.sin(np.pi * t / dur)) * t) * env_mid * 0.22
    sig = lo * env_lo * 0.55 + mid * env_mid * 0.95 + hi * env_hi * 0.32 + sub
    save_wav("apple_whoosh", sig)


def gen_apple_flip():
    dur = 0.22
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    # 前半段轻快空气翻面 + 后半段玻璃卡片落位咔嗒
    air = bandpass_fft(make_pink_noise(n, 29), 700, 2800) * np.exp(-0.5 * ((t - 0.065) / 0.032) ** 2) * 0.65
    t_snap = np.maximum(0.0, t - 0.115)
    mask = (t >= 0.115).astype(np.float32)
    snap_freq = 640.0 + 280.0 * np.exp(-t_snap * 90.0)
    snap = np.sin(2.0 * np.pi * np.cumsum(snap_freq) / SR) * np.exp(-t_snap * 58.0) * mask
    save_wav("apple_flip", air + snap * 0.85)


def gen_apple_slam():
    dur = 0.24
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    # 低频沉稳砸章 + 瞬态纸面冲击
    f_sub = 46.0 + 115.0 * np.exp(-t * 38.0)
    sub = np.sin(2.0 * np.pi * np.cumsum(f_sub) / SR) * (1.0 - np.exp(-t * 420.0)) * np.exp(-t * 16.5)
    thump = bandpass_fft(make_pink_noise(n, 91), 240, 1600) * np.exp(-t * 52.0) * 0.65
    sig = np.tanh((sub * 1.15 + thump * 0.75) * 1.35)
    save_wav("apple_slam", sig)


def gen_apple_switch():
    dur = 0.075
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    # 清晰两段式 iOS 拨动感
    c1 = np.sin(2.0 * np.pi * 1180.0 * t) * np.exp(-t * 140.0)
    t2 = np.maximum(0.0, t - 0.022)
    m2 = (t >= 0.022).astype(np.float32)
    c2 = np.sin(2.0 * np.pi * 1760.0 * t2) * np.exp(-t2 * 110.0) * m2 * 0.75
    save_wav("apple_switch", c1 + c2)


def gen_apple_chime_rise():
    dur = 0.34
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    # 现代玻璃质感双音五度上行（C6 -> G6）
    n1 = (np.sin(2.0 * np.pi * 1046.5 * t) + 0.18 * np.sin(2.0 * np.pi * 2093.0 * t)) * (1.0 - np.exp(-t * 280.0)) * np.exp(-t * 14.0)
    t2 = np.maximum(0.0, t - 0.075)
    m2 = (t >= 0.075).astype(np.float32)
    n2 = (np.sin(2.0 * np.pi * 1568.0 * t2) + 0.15 * np.sin(2.0 * np.pi * 3136.0 * t2)) * (1.0 - np.exp(-t2 * 260.0)) * np.exp(-t2 * 12.0) * m2
    save_wav("apple_chime_rise", n1 * 0.68 + n2 * 0.85)


def gen_apple_slash():
    dur = 0.16
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    # 干脆利落划掉价格的笔刷疾风声
    noise = make_pink_noise(n, 53)
    brush = bandpass_fft(noise, 1100, 4600) * np.exp(-0.5 * ((t - 0.048) / 0.026) ** 2)
    edge = np.sin(2.0 * np.pi * (920.0 - 520.0 * t / dur) * t) * np.exp(-t * 36.0) * 0.35
    save_wav("apple_slash", brush * 0.9 + edge)


if __name__ == "__main__":
    print("Generating V5 Apple Tactile SFX library...")
    gen_apple_pop()
    gen_apple_tick()
    gen_apple_whoosh()
    gen_apple_flip()
    gen_apple_slam()
    gen_apple_switch()
    gen_apple_chime_rise()
    gen_apple_slash()
    print("DONE!")

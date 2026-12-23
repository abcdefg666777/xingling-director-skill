r"""
星零AI小课堂 · V6 IndexTTS 2.5 批量配音与苹果轻底乐混音引擎 (tools/build_audio_indextts25.py)
特性：
  1. 使用 <INDEXTTS_ROOT>\.venv\Scripts\python.exe (CPU 稳定模式，免 4GB 显存崩溃)
  2. 支持 duration_factor (默认 1.08，比默认略慢更稳更有呼吸感)
  3. 自动 normalize_rms + peak <= 0.92 硬限幅，彻底消除原始输出削波触顶
  4. 自动导出 30fps 人声响度包络 envelope 供声波吉祥物实时联动
  5. 支持叠加极克制的苹果发布会质感轻氛围底乐 (-24dB) + 毫秒/比例精准 UI 拟音 sfxBeats
  6. 支持 --only <block_id> 局部重配
"""
import argparse
import json
import math
import os
import sys
import time
import wave
from pathlib import Path
import numpy as np
import soundfile as sf

ROOT = Path(os.environ.get("XINGLING_WORKSPACE", Path.cwd()))
TTS_ROOT = Path(os.environ.get("INDEXTTS_ROOT", "./index-tts-2.5.0"))
CACHE = Path(os.environ.get("INDEXTTS_CACHE", str(ROOT / ".cache" / "indextts25")))
SFX_DIR = ROOT / "assets" / "sfx"
DEFAULT_REF_WAV = str(ROOT / "assets" / "voice_clone" / "ref_xingling_v2_clean.wav")

for var, folder in {
    "TMP": "tmp", "TEMP": "tmp", "TMPDIR": "tmp", "HOME": "home", "USERPROFILE": "home",
    "APPDATA": "home/Roaming", "LOCALAPPDATA": "home/Local", "XDG_CACHE_HOME": "cache",
    "HF_HOME": "hf", "HF_HUB_CACHE": "hf/hub", "MODELSCOPE_CACHE": "modelscope",
    "TORCH_HOME": "torch", "TORCHINDUCTOR_CACHE_DIR": "inductor", "CUDA_CACHE_PATH": "cuda",
    "NUMBA_CACHE_DIR": "numba", "MPLCONFIGDIR": "mpl", "NLTK_DATA": "nltk",
    "PYTHONPYCACHEPREFIX": "pycache",
}.items():
    dest = CACHE / folder
    dest.mkdir(parents=True, exist_ok=True)
    os.environ[var] = str(dest)

os.environ["PATH"] = str(CACHE / "bin") + os.pathsep + os.environ["PATH"]
os.environ["USE_MODELSCOPE"] = "true"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["CUDA_VISIBLE_DEVICES"] = "-1"


def enhance_vocal_clarity(wav: np.ndarray, sr: int) -> np.ndarray:
    """广电级人声清晰度轻润色：85Hz 高通去闷 + 3.2~5.8kHz 轻提 +2.6dB 让声母咬字清晰干脆。"""
    wav = np.asarray(wav, dtype=np.float32)
    n = len(wav)
    if n < 256:
        return wav
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    spec = np.fft.rfft(wav)
    # 85Hz smooth high-pass (remove low rumble/mud)
    hpf = 1.0 / np.sqrt(1.0 + (85.0 / np.maximum(freqs, 1.0)) ** 4)
    # Subtle presence boost around 3.6kHz (bandwidth ~2.4kHz) for crisp consonant articulation
    presence_db = 2.6 * np.exp(-0.5 * ((freqs - 3600.0) / 1400.0) ** 2)
    # Slight low-mid de-mud (-1.2dB around 280Hz)
    demud_db = -1.2 * np.exp(-0.5 * ((freqs - 280.0) / 120.0) ** 2)
    gain = hpf * (10.0 ** ((presence_db + demud_db) / 20.0))
    out = np.fft.irfft(spec * gain, n=n).astype(np.float32)
    return out


def normalize_rms_safe(wav: np.ndarray, target_rms: float = 0.145, max_peak: float = 0.90) -> np.ndarray:
    """安全 RMS 归一化 + 软限幅防削波（彻底杜绝 IndexTTS 2.5 默认 1.0 触顶破音）。"""
    wav = np.asarray(wav, dtype=np.float32)
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    rms = float(np.sqrt(np.mean(wav ** 2))) + 1e-8
    out = wav * min(2.5, target_rms / rms)
    peak = float(np.max(np.abs(out))) + 1e-8
    if peak > max_peak:
        out = out * (max_peak / peak)
    return out.astype(np.float32)


def trim_edges(wav: np.ndarray, sr: int, thresh: float = 0.008, pad_ms: float = 36.0) -> np.ndarray:
    abs_w = np.abs(wav)
    win = max(1, int(sr * 0.012))
    env = np.convolve(abs_w, np.ones(win) / win, mode="same")
    nz = np.where(env > thresh)[0]
    if len(nz) == 0:
        return wav
    pad = int(sr * pad_ms / 1000.0)
    return wav[max(0, int(nz[0]) - pad) : min(len(wav), int(nz[-1]) + pad)]


def compute_voice_envelope(wav: np.ndarray, sr: int, fps: int) -> list[int]:
    hop = sr / float(fps)
    n_frames = int(math.ceil(len(wav) / hop))
    raw_vals = []
    for i in range(n_frames):
        s = int(round(i * hop))
        e = min(len(wav), int(round((i + 1) * hop)))
        seg = wav[s:e]
        rms = float(np.sqrt(np.mean(seg ** 2))) if len(seg) > 0 else 0.0
        raw_vals.append(rms)
    arr = np.asarray(raw_vals, dtype=np.float32)
    ref = float(np.percentile(arr, 95)) + 1e-6
    norm = np.clip((arr / ref) ** 0.72, 0.0, 1.0)
    smoothed = np.zeros_like(norm)
    prev = 0.0
    for i, v in enumerate(norm):
        prev = 0.55 * float(v) + 0.45 * prev
        smoothed[i] = prev
    return [int(round(x * 100)) for x in smoothed]


def read_sfx_resampled(path: Path, target_sr: int) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        sr, nch = wf.getframerate(), wf.getnchannels()
        arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if nch > 1:
            arr = arr.reshape(-1, nch).mean(axis=1)
    if sr != target_sr:
        arr = np.interp(
            np.linspace(0, len(arr) - 1, int(round(len(arr) * target_sr / sr))),
            np.arange(len(arr)),
            arr,
        ).astype(np.float32)
    return arr


def generate_apple_ambient_bed(n_samples: int, sr: int) -> np.ndarray:
    """合成极其克制的 Apple 产品发布会质感现代轻电音氛围底乐（纯数学正弦/三角/柔脉冲，零版权风险）。"""
    t = np.arange(n_samples, dtype=np.float32) / float(sr)
    # 108 BPM 四和弦循环：Fmaj7 -> G6 -> Em7 -> Am7（清透现代、绝不沉闷抢人声）
    bar_sec = 4.0 * 60.0 / 108.0
    chords = [
        [174.61, 220.00, 261.63, 329.63],  # Fmaj7
        [196.00, 246.94, 293.66, 329.63],  # G6
        [164.81, 196.00, 246.94, 293.66],  # Em7
        [220.00, 261.63, 329.63, 392.00],  # Am7
    ]
    pad = np.zeros(n_samples, dtype=np.float32)
    chord_idx = np.floor(t / bar_sec).astype(np.int32) % 4
    phase_in_bar = (t % bar_sec) / bar_sec
    # 每小节平滑呼吸淡入淡出
    bar_env = np.sin(np.pi * np.clip(phase_in_bar, 0.0, 1.0)) ** 0.35

    for ci, freqs in enumerate(chords):
        m = (chord_idx == ci).astype(np.float32)
        if not np.any(m):
            continue
        chord_sig = np.zeros(n_samples, dtype=np.float32)
        for fi, freq in enumerate(freqs):
            # 基频轻垫 + 极淡柔和泛音
            chord_sig += np.sin(2.0 * np.pi * freq * t) * (0.28 if fi == 0 else 0.16)
        pad += chord_sig * m * bar_env

    # 叠加极轻的 8 分音符玻璃点状脉冲（苹果 Keynote 科技呼吸感）
    eighth = 60.0 / 108.0 / 2.0
    step_t = t % eighth
    step_n = np.floor(t / eighth).astype(np.int32)
    pulse_env = np.exp(-step_t * 22.0) * (1.0 - np.exp(-step_t * 320.0))
    arp = np.zeros(n_samples, dtype=np.float32)
    for ci, freqs in enumerate(chords):
        m = (chord_idx == ci).astype(np.float32)
        f_pick = np.take(np.array([freqs[0]*2, freqs[1]*2, freqs[2]*2, freqs[3]*2], dtype=np.float32), step_n % 4)
        # 偶发轻音，留呼吸空隙
        gate = ((step_n % 2) == 0).astype(np.float32) * 0.7 + 0.3
        arp += np.sin(2.0 * np.pi * f_pick * t) * pulse_env * m * gate * 0.16

    bed = pad * 0.62 + arp * 0.38
    # 头尾 0.8s 柔和淡入淡出
    fi = min(n_samples, int(0.8 * sr))
    bed[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    bed[-fi:] *= np.linspace(1.0, 0.0, fi, dtype=np.float32)
    # 归一化到 RMS=1 方便精确按 dB 混音
    rms = float(np.sqrt(np.mean(bed ** 2))) + 1e-8
    return (bed / rms).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--only", nargs="+", default=None)
    ap.add_argument("--ref-wav", default=DEFAULT_REF_WAV)
    ap.add_argument("--bgm-db", type=float, default=-26.0, help="轻氛围底乐相对 RMS dB（默认 -26dB 极克制不抢人声）")
    ap.add_argument("--no-bgm", action="store_true")
    args = ap.parse_args()

    cfg = json.loads(Path(args.script).read_text(encoding="utf-8"))
    episode_id = cfg["episodeId"]
    fps = int(cfg.get("fps", 30))
    dur_factor = float(cfg.get("durationFactor", 1.04))
    temperature = float(cfg.get("temperature", 0.52))
    top_p = float(cfg.get("topP", 0.65))
    top_k = int(cfg.get("topK", 15))
    blocks = cfg["blocks"]
    out_voices_dir = Path(cfg["outVoicesDir"])
    out_master_wav = Path(cfg["outMasterWav"])
    out_timeline = Path(cfg["outTimeline"])
    for p in (out_voices_dir, out_master_wav.parent, out_timeline.parent):
        p.mkdir(parents=True, exist_ok=True)

    only_ids = set(args.only) if args.only else None
    need_gen = [
        b["id"] for b in blocks
        if (only_ids is not None and b["id"] in only_ids)
        or (only_ids is None and not (out_voices_dir / f"{b['id']}.wav").exists())
    ]

    sr = 22050
    if need_gen:
        os.chdir(TTS_ROOT)
        sys.path.insert(0, str(TTS_ROOT))
        from indextts.infer_v2_5 import IndexTTS2

        t0 = time.perf_counter()
        tts = IndexTTS2(
            cfg_path="checkpoints/config.yaml",
            model_dir="checkpoints",
            use_bf16=False,
            device="cpu",
            use_cuda_kernel=False,
            use_qwen_emo=False,
        )
        print(f"[IndexTTS 2.5 CPU] loaded in {time.perf_counter()-t0:.1f}s (duration_factor={dur_factor})", flush=True)

        for idx, blk in enumerate(blocks, 1):
            bid = blk["id"]
            if bid not in need_gen:
                continue
            tb = time.perf_counter()
            raw_path = out_voices_dir / f"{bid}_raw.wav"
            clean_path = out_voices_dir / f"{bid}.wav"
            tts.infer(
                spk_audio_prompt=args.ref_wav,
                text=blk["tts"],
                output_path=str(raw_path),
                lang="zh",
                interval_silence=120,
                duration_factor=dur_factor,
                temperature=temperature,
                top_p=top_p,
                top_k=top_k,
                verbose=False,
            )
            wav, sr = sf.read(str(raw_path), dtype="float32")
            wav = enhance_vocal_clarity(trim_edges(wav, sr), sr)
            wav = normalize_rms_safe(wav, target_rms=0.148, max_peak=0.90)
            sf.write(str(clean_path), wav, sr, subtype="PCM_16")
            raw_path.unlink(missing_ok=True)
            print(f"  [{idx:02d}/{len(blocks)}] {bid}: {len(wav)/sr:.2f}s (gen {time.perf_counter()-tb:.1f}s) | {blk['tts']}", flush=True)
    else:
        _, sr = sf.read(str(out_voices_dir / f"{blocks[0]['id']}.wav"), dtype="float32")

    # 拼装主音轨 + 包络 + UI 拟音 + 极克制轻电音氛围底乐
    cur_sec = 0.12
    chunks = [np.zeros(int(round(cur_sec * sr)), dtype=np.float32)]
    sfx_events = []
    scenes_meta = {}
    blocks_out = []

    for blk in blocks:
        bid = blk["id"]
        sc = blk["scene"]
        wav, fsr = sf.read(str(out_voices_dir / f"{bid}.wav"), dtype="float32")
        if fsr != sr:
            wav = np.interp(
                np.linspace(0, len(wav) - 1, int(round(len(wav) * sr / fsr))),
                np.arange(len(wav)),
                wav,
            ).astype(np.float32)
        wav = normalize_rms_safe(wav, target_rms=0.145, max_peak=0.90)
        dur = len(wav) / sr
        s0, s1 = cur_sec, cur_sec + dur

        if blk.get("sfxBefore"):
            sname, gdb = blk["sfxBefore"]
            sfx_events.append((max(0.0, s0 - 0.08), sname, float(gdb)))
        for beat in blk.get("sfxBeats", []):
            if isinstance(beat, dict):
                off = float(beat["frac"]) * dur if "frac" in beat else float(beat.get("offsetSec", 0.0))
                sfx_events.append((max(0.0, s0 + off), str(beat["name"]), float(beat.get("db", -14.0))))

        if sc not in scenes_meta:
            scenes_meta[sc] = {
                "startSec": round(s0, 4),
                "endSec": round(s1, 4),
                "startFrame": int(round(s0 * fps)),
                "endFrame": int(round(s1 * fps)),
                "tts": blk["tts"],
                "blocks": [bid],
                "cues": [0],
            }
        else:
            scenes_meta[sc]["endSec"] = round(s1, 4)
            scenes_meta[sc]["endFrame"] = int(round(s1 * fps))
            scenes_meta[sc]["tts"] += blk["tts"]
            scenes_meta[sc]["blocks"].append(bid)

        blocks_out.append({
            "id": bid,
            "scene": sc,
            "tts": blk["tts"],
            "startSec": round(s0, 4),
            "endSec": round(s1, 4),
            "startFrame": int(round(s0 * fps)),
            "endFrame": int(round(s1 * fps)),
        })

        gap = float(blk.get("gapAfter", 0.14))
        chunks.append(wav)
        chunks.append(np.zeros(int(round(gap * sr)), dtype=np.float32))
        cur_sec = s1 + gap

    voice_only = np.concatenate(chunks)
    voice_env = compute_voice_envelope(voice_only, sr, fps)
    master = voice_only.copy()

    # 叠入极克制苹果发布会轻氛围底乐
    if not args.no_bgm:
        bed = generate_apple_ambient_bed(len(master), sr)
        voice_rms = float(np.sqrt(np.mean(voice_only ** 2))) + 1e-8
        bed_gain = voice_rms * (10.0 ** (args.bgm_db / 20.0))
        master += bed * bed_gain

    # 叠入 UI 物理拟音
    for t_s, sname, gdb in sfx_events:
        sp = SFX_DIR / f"{sname}.wav"
        if sp.exists():
            sa = read_sfx_resampled(sp, sr) * (10.0 ** (gdb / 20.0))
            i0 = int(round(t_s * sr))
            i1 = min(len(master), i0 + len(sa))
            if i1 > i0:
                master[i0:i1] += sa[: i1 - i0]

    # 终极防削波硬限幅 <= 0.94
    peak = float(np.max(np.abs(master))) + 1e-8
    if peak > 0.94:
        master *= (0.94 / peak)
    sf.write(str(out_master_wav), master.astype(np.float32), sr, subtype="PCM_16")

    total_sec = len(master) / sr
    total_frames = int(math.ceil(total_sec * fps))
    tl = {
        "episode": episode_id,
        "fps": fps,
        "sampleRate": sr,
        "voiceEngine": f"IndexTTS 2.5 (CPU, duration_factor={dur_factor}, safe_rms_limit)",
        "durationSec": round(total_sec, 3),
        "durationInFrames": total_frames,
        "audioFile": cfg["audioPublicRel"],
        "scenes": scenes_meta,
        "blocks": blocks_out,
        "envelope": voice_env,
        "segments": [],
    }
    out_timeline.write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDONE IndexTTS 2.5 Audio: {total_sec:.2f}s ({total_frames}f @ {fps}fps) peak={float(np.max(np.abs(master))):.3f} -> {out_master_wav}", flush=True)


if __name__ == "__main__":
    main()

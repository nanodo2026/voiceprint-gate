#!/usr/bin/env python3
"""
Voiceprint gate prototype.

Mic audio -> speaker-verification filter -> only the enrolled speaker passes,
everyone else becomes silence.

Embedder (default): WeSpeaker ResNet34-LM (VoxCeleb) ONNX, 256-d embedding,
80-dim log-mel fbank input. Model file: models/voxceleb_resnet34_LM.onnx
Fallback embedder (--embedder mfcc): mean/std of MFCCs. Clearly weaker;
only for when the ONNX model / onnxruntime is unavailable.

Streaming design (for the Windows APO / virtual-mic port):
  mic -> ring buffer with ~1.0 s lookahead -> every 0.25 s, score the last
  1.5 s window against the enrolled embedding -> gain 1 if cosine >= thr
  else gain 0, with 30 ms ramps -> virtual mic output.
  The lookahead means the first syllable is judged before it is emitted,
  at the cost of ~1 s extra latency. This file implements the same logic
  offline on wav files (windowed scoring + gain), plus a segment mode
  that splits on silence and judges whole turns (better for file tests).
"""
import argparse, json, math, os, sys
import numpy as np

SR = 16000
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MODEL = os.path.join(HERE, "models", "voxceleb_resnet34_LM.onnx")

# ---------- audio io (wav via stdlib/soundfile, anything else via ffmpeg) ----------
def load_wav(path, sr=SR):
    """Return float32 mono waveform at sr. Uses soundfile if present,
    else stdlib wave; non-wav / resample goes through ffmpeg if available."""
    import subprocess, tempfile
    ext = os.path.splitext(path)[1].lower()
    need_ffmpeg = ext not in (".wav",)
    data = None; rate = None
    if not need_ffmpeg:
        try:
            import soundfile as sf
            data, rate = sf.read(path, dtype="float32", always_2d=False)
            if data.ndim > 1: data = data.mean(axis=1)
        except Exception:
            need_ffmpeg = True
    if need_ffmpeg or (rate is not None and rate != sr):
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            tmp = tf.name
        try:
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", path,
                            "-ar", str(sr), "-ac", "1", tmp], check=True)
            import soundfile as sf
            data, rate = sf.read(tmp, dtype="float32")
        finally:
            os.unlink(tmp)
    return np.asarray(data, dtype=np.float32).flatten()

def save_wav(path, data, sr=SR):
    import soundfile as sf
    sf.write(path, np.clip(data, -1, 1).astype(np.float32), sr, subtype="PCM_16")

# ---------- kaldi-style log-mel fbank (matches WeSpeaker training recipe) ----------
_FB_CACHE={}
def fbank(wav, sr=SR, num_mel=80, frame_len_ms=25, frame_shift_ms=10, cmn=True):
    wav = wav.astype(np.float64)
    # scale like kaldi (int16 range) -- log offset cancels in CMN, kept for parity
    wav = wav * 32768.0
    frame_len = int(sr * frame_len_ms / 1000)
    frame_shift = int(sr * frame_shift_ms / 1000)
    if len(wav) < frame_len:
        wav = np.pad(wav, (0, frame_len - len(wav)))
    n_frames = 1 + (len(wav) - frame_len) // frame_shift
    idx = np.arange(frame_len)[None, :] + frame_shift * np.arange(n_frames)[:, None]
    frames = wav[idx].copy()
    # DC removal + pre-emphasis 0.97
    frames -= frames.mean(axis=1, keepdims=True)
    frames[:, 1:] -= 0.97 * frames[:, :-1]
    frames[:, 0] *= (1 - 0.97)
    cache_key=(sr,num_mel,frame_len)
    if cache_key in _FB_CACHE:
        window, fb = _FB_CACHE[cache_key]
        frames *= window
        fft_size = 1 << int(math.ceil(math.log2(frame_len)))
        spec = np.fft.rfft(frames, n=fft_size, axis=1)
        power = (spec.real ** 2 + spec.imag ** 2)
        mel_energy = power @ fb.T
        feats = np.log(np.maximum(mel_energy, 1e-10))
        if cmn:
            feats -= feats.mean(axis=0, keepdims=True)
        return feats.astype(np.float32)
    # povey window
    n = np.arange(frame_len)
    window = (0.5 - 0.5 * np.cos(2 * np.pi * n / (frame_len - 1))) ** 0.85
    frames *= window
    fft_size = 1 << int(math.ceil(math.log2(frame_len)))
    spec = np.fft.rfft(frames, n=fft_size, axis=1)
    power = (spec.real ** 2 + spec.imag ** 2)
    # mel filterbank 20 Hz .. sr/2
    def hz2mel(h): return 1127.0 * np.log(1.0 + h / 700.0)
    def mel2hz(m): return 700.0 * (np.exp(m / 1127.0) - 1.0)
    low, high = 20.0, sr / 2.0
    mel_pts = np.linspace(hz2mel(low), hz2mel(high), num_mel + 2)
    hz_pts = mel2hz(mel_pts)
    bins = np.floor((fft_size + 1) * hz_pts / sr).astype(int)
    fb = np.zeros((num_mel, fft_size // 2 + 1))
    for i in range(num_mel):
        a, b, c = bins[i], bins[i + 1], bins[i + 2]
        for j in range(a, b):
            if b > a: fb[i, j] = (j - a) / (b - a)
        for j in range(b, c):
            if c > b: fb[i, j] = (c - j) / (c - b)
    _FB_CACHE[cache_key] = (window, fb)
    mel_energy = power @ fb.T
    feats = np.log(np.maximum(mel_energy, 1e-10))
    if cmn:
        feats -= feats.mean(axis=0, keepdims=True)  # CMN, as in WeSpeaker recipe
    return feats.astype(np.float32)

# ---------- embedders ----------
class WeSpeakerEmbedder:
    name = "wespeaker-resnet34-LM-onnx"
    def __init__(self, model=DEFAULT_MODEL):
        import onnxruntime as ort
        if not os.path.exists(model):
            raise FileNotFoundError(f"model not found: {model}")
        self.sess = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
        self.input_name = self.sess.get_inputs()[0].name
    def embed(self, wav):
        feats = fbank(wav)[None, :, :]           # [1, T, 80]
        emb = self.sess.run(None, {self.input_name: feats})[0][0]
        return (emb / (np.linalg.norm(emb) + 1e-9)).astype(np.float32)

class MfccEmbedder:
    """Fallback only: MFCC mean+std. Much weaker than a trained model."""
    name = "mfcc-fallback-WEAK"
    def embed(self, wav):
        feats = fbank(wav, num_mel=40, cmn=False)
        # DCT-II to 20 cepstra
        N = feats.shape[1]; K = 20
        n = np.arange(N); k = np.arange(K)[:, None]
        dct = np.cos(np.pi * k * (2 * n + 1) / (2 * N))
        mfcc = feats @ dct.T
        v = np.concatenate([mfcc.mean(axis=0), mfcc.std(axis=0)])
        return (v / (np.linalg.norm(v) + 1e-9)).astype(np.float32)

def get_embedder(kind, model=DEFAULT_MODEL):
    if kind == "mfcc":
        return MfccEmbedder()
    try:
        return WeSpeakerEmbedder(model)
    except Exception as e:
        print(f"[warn] WeSpeaker unavailable ({e}); falling back to MFCC (weak)", file=sys.stderr)
        return MfccEmbedder()

def cosine(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))

# ---------- enroll ----------
def enroll(embedder, wav_paths, out_path, speaker="owner"):
    embs, used = [], []
    for p in wav_paths:
        wav = load_wav(p)
        # split long files into <=6 s chunks, embed each, average
        chunk = 6 * SR
        for s in range(0, max(len(wav), 1), chunk):
            seg = wav[s:s + chunk]
            if len(seg) < 0.8 * SR:
                continue
            embs.append(embedder.embed(seg)); used.append(f"{p}[{s/SR:.1f}s]")
    if not embs:
        raise SystemExit("no usable enrollment audio (>=0.8 s chunks needed)")
    mean = np.mean(embs, axis=0)
    mean = (mean / np.linalg.norm(mean)).astype(np.float32)
    np.savez(out_path, embedding=mean, embedder=embedder.name, speaker=speaker)
    meta = {"speaker": speaker, "embedder": embedder.name, "chunks": used,
            "dim": int(mean.shape[0])}
    with open(out_path + ".json", "w") as f:
        json.dump(meta, f, indent=2)
    return meta

def load_enrollment(path):
    d = np.load(path, allow_pickle=False)
    return d["embedding"], str(d["embedder"]), str(d["speaker"])

# ---------- gate ----------
def vad_segments(wav, sr=SR, thresh_db=-40, min_silence=0.35, min_speech=0.25):
    """Energy VAD -> list of (start, end) speech segments in seconds."""
    frame = int(0.02 * sr)
    n = len(wav) // frame
    if n == 0: return []
    e = np.sqrt(np.mean(wav[:n * frame].reshape(n, frame) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(e + 1e-9)
    peak = db.max()
    active = db > max(peak + thresh_db, -55)
    segs, start = [], None
    gap = int(min_silence / 0.02)
    i = 0
    while i < n:
        if active[i] and start is None:
            start = i
        if start is not None and (not active[i:i + gap].any() or i == n - 1):
            end = i + 1
            if (end - start) * 0.02 >= min_speech:
                segs.append((start * 0.02, end * 0.02))
            start = None
            i = end
            continue
        i += 1
    return segs

def gate_segments(embedder, enroll_emb, wav, threshold=0.35, pad=0.15):
    """Judge each VAD turn as a whole; silence turns that are not the enrollee."""
    out = np.zeros_like(wav)
    decisions = []
    for (a, b) in vad_segments(wav):
        seg = wav[int(a * SR):int(b * SR)]
        score = cosine(embedder.embed(seg), enroll_emb) if len(seg) >= 0.5 * SR else -1.0
        keep = score >= threshold
        decisions.append({"start": round(a, 2), "end": round(b, 2),
                          "score": round(score, 3), "keep": bool(keep)})
        if keep:
            s = max(0, int((a - pad) * SR)); e = min(len(wav), int((b + pad) * SR))
            out[s:e] = wav[s:e]
    return out, decisions

def gate_windows(embedder, enroll_emb, wav, threshold=0.35,
                 window=1.5, hop=0.25, lookahead=1.0):
    """Streaming-style gate: score trailing `window`s every `hop`, apply gain
    with `lookahead` delay (documented design; offline it just shifts gain
    decisions earlier relative to emission). Returns gated wav + decisions."""
    gain = np.zeros(len(wav), dtype=np.float32)
    decisions = []
    t = 0.0
    while t < len(wav) / SR:
        # Lookahead: decision for output [t, t+hop] uses audio up to
        # t+lookahead+hop (already in the ring buffer when emitted),
        # so onsets are not clipped. Score window ends at t+lookahead+hop.
        end = t + lookahead + hop
        a = max(0.0, end - window)
        seg = wav[int(a * SR):int(end * SR)]
        if len(seg) >= 0.5 * SR and np.sqrt(np.mean(seg ** 2)) > 1e-4:
            score = cosine(embedder.embed(seg), enroll_emb)
        else:
            score = -1.0
        keep = score >= threshold
        decisions.append({"t": round(t, 2), "score": round(score, 3), "keep": bool(keep)})
        if keep:
            gain[int(t * SR):int((t + hop) * SR)] = 1.0
        t += hop
    # smooth gain edges (30 ms ramp) to avoid clicks
    ramp = int(0.03 * SR)
    if ramp > 1:
        kernel = np.ones(ramp) / ramp
        gain = np.convolve(gain, kernel, mode="same").clip(0, 1)
    return wav * gain, decisions

# ---------- CLI ----------
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("enroll", "gate", "score"):
        p = sub.add_parser(name)
        p.add_argument("--embedder", choices=["wespeaker", "mfcc"], default="wespeaker")
        p.add_argument("--model", default=DEFAULT_MODEL)
    sub.choices["enroll"].add_argument("wavs", nargs="+")
    sub.choices["enroll"].add_argument("--out", default=os.path.join(HERE, "enroll.npz"))
    sub.choices["enroll"].add_argument("--speaker", default="owner")
    g = sub.choices["gate"]
    g.add_argument("wav"); g.add_argument("--enroll", default=os.path.join(HERE, "enroll.npz"))
    g.add_argument("--out", default=os.path.join(HERE, "gated.wav"))
    g.add_argument("--threshold", type=float, default=0.35)
    g.add_argument("--mode", choices=["segments", "windows"], default="segments")
    s = sub.choices["score"]
    s.add_argument("wavs", nargs="+"); s.add_argument("--enroll", default=os.path.join(HERE, "enroll.npz"))
    args = ap.parse_args()

    embedder = get_embedder(args.embedder, args.model)
    if args.cmd == "enroll":
        meta = enroll(embedder, args.wavs, args.out, args.speaker)
        print(json.dumps(meta, indent=2)); print(f"saved {args.out}")
    elif args.cmd == "score":
        emb, ename, speaker = load_enrollment(args.enroll)
        print(f"enrolled: {speaker} via {ename}")
        for p in args.wavs:
            wav = load_wav(p)
            print(f"{cosine(embedder.embed(wav), emb):.3f}  {p}  ({len(wav)/SR:.1f}s)")
    elif args.cmd == "gate":
        emb, ename, speaker = load_enrollment(args.enroll)
        wav = load_wav(args.wav)
        fn = gate_segments if args.mode == "segments" else gate_windows
        out, decisions = fn(embedder, emb, wav, threshold=args.threshold)
        save_wav(args.out, out)
        print(f"enrolled={speaker} embedder={ename} threshold={args.threshold} mode={args.mode}")
        for d in decisions: print(d)
        kept = float(np.sqrt(np.mean(out ** 2))); orig = float(np.sqrt(np.mean(wav ** 2)))
        print(f"wrote {args.out}  rms {orig:.4f} -> {kept:.4f}")

if __name__ == "__main__":
    main()

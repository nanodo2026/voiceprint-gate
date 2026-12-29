#!/usr/bin/env python3
"""Streaming voiceprint gate (platform-independent, unit-testable).

Audio is pushed in small chunks (16 kHz mono float32). Output is the same
audio delayed by `lookahead` seconds, multiplied by a gain that is 1 only
when the trailing scoring window matches the enrolled speaker.

Why the delay: a voiceprint decision needs ~1 s of speech. Delaying the
output by that much means the first syllable of the owner's turn is judged
before it is emitted, and another person's first syllable never leaks.
Cost: ~1 s extra latency in conversation. That is the design trade we
accepted in the prototype discussion.

This module has NO audio-device code, so it runs and is tested on Linux.
The Windows device I/O lives in voiceprint_gate_win.py.
"""
import time
import numpy as np

SR = 16000


class StreamingGate:
    def __init__(self, embedder, enroll_emb, threshold=0.35,
                 window=1.5, hop=0.25, lookahead=1.0, sr=SR,
                 vad_rms=1e-4, ramp_ms=30):
        self.embedder = embedder
        self.enroll_emb = enroll_emb
        self.threshold = threshold
        self.window = window
        self.hop = hop
        self.lookahead = lookahead
        self.sr = sr
        self.vad_rms = vad_rms
        self.ramp = max(1, int(ramp_ms / 1000 * sr))
        self._buf = np.zeros(0, dtype=np.float32)   # all audio received, not yet trimmed
        self._buf_start = 0                          # absolute sample index of _buf[0]
        self._received = 0                           # absolute count received
        self._emitted = 0                            # absolute count emitted
        self._gain = 0.0                             # current smoothed gain
        self.last_score = -1.0
        self.last_keep = False
        self.last_rms = 0.0
        self.decisions = []                          # (t_out, score, keep, infer_ms)
        self._hold_until = -1.0  # hysteresis: brief score dips at turn tails

    def push(self, chunk):
        """Push float32 mono chunk at self.sr. Returns gated output chunk
        (possibly empty) for audio that is now `lookahead` old."""
        chunk = np.asarray(chunk, dtype=np.float32).flatten()
        if len(chunk):
            self._buf = np.concatenate([self._buf, chunk])
            self._received += len(chunk)
        hop_n = int(self.hop * self.sr)
        delay_n = int(self.lookahead * self.sr)
        out_parts = []
        # Emit in hop-sized steps once enough lookahead audio exists.
        while self._emitted + hop_n + delay_n <= self._received:
            t_out = self._emitted / self.sr
            # Scoring window: the `window` seconds ending at the newest
            # audio we are allowed to look at (emitted + hop + lookahead).
            end_abs = self._emitted + hop_n + delay_n
            start_abs = max(0, end_abs - int(self.window * self.sr))
            seg = self._slice(start_abs, end_abs)
            t0 = time.perf_counter()
            if len(seg) >= 0.5 * self.sr and float(np.sqrt(np.mean(seg ** 2))) > self.vad_rms:
                emb = self.embedder.embed(seg)
                score = float(np.dot(emb, self.enroll_emb) /
                              (np.linalg.norm(emb) * np.linalg.norm(self.enroll_emb) + 1e-9))
            else:
                score = -1.0
            infer_ms = (time.perf_counter() - t0) * 1000
            keep = score >= self.threshold
            if keep:
                self._hold_until = t_out + 0.5
            elif score >= self.threshold - 0.12 and t_out <= self._hold_until:
                keep = True  # tail of the owner's turn, window filling with silence
            self.last_score, self.last_keep = score, keep
            self.decisions.append((round(t_out, 2), round(score, 3), bool(keep),
                                   round(infer_ms, 1)))
            raw = self._slice(self._emitted, self._emitted + hop_n)
            self.last_rms = float(np.sqrt(np.mean(raw ** 2))) if len(raw) else 0.0
            target = 1.0 if keep else 0.0
            gain = np.empty(len(raw), dtype=np.float32)
            if target == self._gain:
                gain[:] = target
            else:  # 30 ms ramp at chunk start to avoid clicks
                r = min(self.ramp, len(raw))
                gain[:r] = np.linspace(self._gain, target, r, endpoint=False)
                gain[r:] = target
            self._gain = target
            out_parts.append(raw * gain)
            self._emitted += hop_n
        self._trim()
        if not out_parts:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(out_parts)

    def flush(self):
        """Emit the remaining delayed tail at end of stream (file tests)."""
        # Pad with lookahead of silence so the tail gets judged and emitted.
        return self.push(np.zeros(int(self.lookahead * self.sr) + int(self.hop * self.sr),
                                   dtype=np.float32))

    def _slice(self, a_abs, b_abs):
        a = max(0, a_abs - self._buf_start)
        b = max(a, b_abs - self._buf_start)
        return self._buf[a:b]

    def _trim(self):
        # Keep only what future scoring windows can still need.
        keep_from = max(0, self._emitted - int(self.window * self.sr))
        drop = keep_from - self._buf_start
        if drop > self.sr:  # trim in >=1 s steps
            self._buf = self._buf[drop:]
            self._buf_start += drop


def resample_linear(x, src_sr, dst_sr):
    """Cheap linear resampler; good enough for speech gate I/O.
    (The scoring path always works at 16 kHz.)"""
    x = np.asarray(x, dtype=np.float32).flatten()
    if src_sr == dst_sr or len(x) == 0:
        return x
    n_out = int(round(len(x) * dst_sr / src_sr))
    if n_out == 0:
        return np.zeros(0, dtype=np.float32)
    pos = np.linspace(0, len(x) - 1, n_out)
    return np.interp(pos, np.arange(len(x)), x).astype(np.float32)

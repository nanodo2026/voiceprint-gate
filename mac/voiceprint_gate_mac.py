#!/usr/bin/env python3
"""macOS voiceprint gate app (user-mode, virtual-audio route).

Route (mirrors the Windows VB-CABLE route verified 2026-12-29):

  real mic / headset
      -> this app (captures mic via CoreAudio through sounddevice)
      -> voiceprint gate (WeSpeaker ONNX, ~1 s lookahead ring buffer)
      -> "BlackHole 2ch"  (virtual audio device, output side)
      -> "BlackHole 2ch" also appears as an input device
      -> select "BlackHole 2ch" as the mic in Muse / Chrome

Only the enrolled owner's voice reaches Muse; anyone else in the room becomes
silence before Muse ever hears them.

STATUS: new. The gate core is identical to the Windows build (verified live
on Windows 2026-12-29: owner PASS, another voice BLOCK), but this macOS
route has not yet been verified on real Mac hardware by the authors. If it
misbehaves, please report it (see "Support / reporting problems" in the
top-level README) with your --list output and PASS/BLOCK scores.

The naming trap, macOS edition: BlackHole uses ONE name, "BlackHole 2ch",
for both sides. The gate writes to it as an OUTPUT device; Muse/Chrome
records from it as an INPUT device. Never pick BlackHole as the gate's
--input: the gate would listen to its own (silent) output and show constant
BLOCK with score -1.000. Use --list first and pass explicit --input/--output.

Usage (macOS, in this folder):
  python3 -m pip install -r requirements.txt
  python3 voiceprint_gate_mac.py --list
  python3 voiceprint_gate_mac.py                  # auto-pick mic + BlackHole
  python3 voiceprint_gate_mac.py --input 1 --output 3 --threshold 0.35

First run: macOS will ask for microphone permission for your terminal app
(System Settings -> Privacy & Security -> Microphone). Grant it, or the gate
hears silence.
"""
import argparse
import os
import queue
import sys
import threading

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from gate_stream import StreamingGate, resample_linear, SR  # noqa: E402
import voiceprint_core as core  # noqa: E402

DEFAULT_MODEL = os.path.join(HERE, "models", "voxceleb_resnet34_LM.onnx")
DEFAULT_ENROLL = os.path.join(HERE, "enroll.npz")


def list_devices(sd):
    print("=== Audio devices (sounddevice / CoreAudio) ===")
    for i, d in enumerate(sd.query_devices()):
        kind = []
        if d["max_input_channels"] > 0:
            kind.append(f"IN x{d['max_input_channels']}")
        if d["max_output_channels"] > 0:
            kind.append(f"OUT x{d['max_output_channels']}")
        print(f"[{i:2d}] {'/'.join(kind):10s} {int(d['default_samplerate'])} Hz  {d['name']}")
    print()
    print("Pick: --input = your real mic/headset (NOT BlackHole),")
    print("      --output = 'BlackHole 2ch' (output side).")
    print("Then in Muse/Chrome select microphone = 'BlackHole 2ch' (input side).")


def pick_device(sd, want, needle, is_input):
    """want: index or name substring from CLI (may be None -> auto by needle)."""
    devices = sd.query_devices()
    chan_key = "max_input_channels" if is_input else "max_output_channels"
    if want is not None:
        if str(want).isdigit():
            return int(want)
        for i, d in enumerate(devices):
            if want.lower() in d["name"].lower() and d[chan_key] > 0:
                return i
        raise SystemExit(f"device not found: {want!r} (run --list)")
    cands = [i for i, d in enumerate(devices)
             if needle.lower() in d["name"].lower() and d[chan_key] > 0]
    if not cands:
        return None
    return cands[0]


def main():
    ap = argparse.ArgumentParser(description="macOS voiceprint gate -> BlackHole")
    ap.add_argument("--list", action="store_true", help="list audio devices and exit")
    ap.add_argument("--input", default=None, help="mic device index or name substring")
    ap.add_argument("--output", default=None,
                    help="output device index or name substring (default: BlackHole)")
    ap.add_argument("--threshold", type=float, default=0.35,
                    help="cosine threshold; owner scored ~0.83 in our Windows test, "
                         "others <=0.12 (default 0.35)")
    ap.add_argument("--lookahead", type=float, default=1.0, help="delay seconds (default 1.0)")
    ap.add_argument("--enroll", default=DEFAULT_ENROLL)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--samplerate", type=int, default=48000,
                    help="device sample rate for mic/BlackHole (default 48000; "
                         "must match BlackHole's rate in Audio MIDI Setup)")
    args = ap.parse_args()

    try:
        import sounddevice as sd
    except ImportError:
        raise SystemExit("sounddevice missing. Run:  python3 -m pip install -r requirements.txt")

    if args.list:
        list_devices(sd)
        return

    in_dev = pick_device(sd, args.input, "", True) if args.input else None
    if in_dev is None:
        in_dev = sd.default.device[0]  # system default mic
    out_dev = pick_device(sd, args.output, "BlackHole", False)
    if out_dev is None:
        list_devices(sd)
        raise SystemExit(
            "\nBlackHole not found. Install it first (see README.md: "
            "brew install blackhole-2ch),\nthen log out/in or reboot, and run again. "
            "Or pass --output <index> for another virtual device.")

    in_info, out_info = sd.query_devices(in_dev), sd.query_devices(out_dev)
    if "blackhole" in in_info["name"].lower():
        raise SystemExit(
            f"Refusing to run: --input [{in_dev}] {in_info['name']} is BlackHole itself.\n"
            "The gate would listen to its own silent output. "
            "Pass --input <your real mic index> (see --list).")
    print(f"mic    : [{in_dev}] {in_info['name']}")
    print(f"output : [{out_dev}] {out_info['name']}   (Muse/Chrome mic = BlackHole 2ch)")
    print(f"threshold={args.threshold}  lookahead={args.lookahead}s  rate={args.samplerate}")

    embedder = core.WeSpeakerEmbedder(args.model)
    enroll_emb, ename, speaker = core.load_enrollment(args.enroll)
    print(f"enrolled speaker: {speaker} via {ename}")
    gate = StreamingGate(embedder, enroll_emb, threshold=args.threshold,
                         lookahead=args.lookahead)

    in_q = queue.Queue()    # mic chunks, already resampled to 16 kHz
    out_q = queue.Queue()   # gated chunks at device rate, ready to play
    block = int(args.samplerate * 0.05)  # 50 ms device blocks

    def in_cb(indata, frames, time_info, status):
        if status:
            print(f"[mic] {status}", file=sys.stderr)
        mono = indata.mean(axis=1) if indata.ndim > 1 else indata.flatten()
        in_q.put(resample_linear(mono, args.samplerate, SR))

    leftover = [np.zeros(0, dtype=np.float32)]  # gated audio not yet played

    def out_cb(outdata, frames, time_info, status):
        if status:
            print(f"[out] {status}", file=sys.stderr)
        need = frames
        buf = leftover[0]
        while len(buf) < need:
            try:
                buf = np.concatenate([buf, out_q.get_nowait()])
            except queue.Empty:
                break
        if len(buf) < need:
            buf = np.concatenate([buf, np.zeros(need - len(buf), dtype=np.float32)])
            leftover[0] = np.zeros(0, dtype=np.float32)
        else:
            leftover[0] = buf[need:]
            buf = buf[:need]
        outdata[:, 0] = np.clip(buf, -1, 1)
        if outdata.shape[1] > 1:
            outdata[:, 1] = outdata[:, 0]

    stop = threading.Event()

    def worker():
        pending = np.zeros(0, dtype=np.float32)
        hop_n = int(gate.hop * SR)
        while not stop.is_set():
            try:
                pending = np.concatenate([pending, in_q.get(timeout=0.2)])
            except queue.Empty:
                continue
            while len(pending) >= hop_n:
                gated = gate.push(pending[:hop_n])
                pending = pending[hop_n:]
                if len(gated):
                    out_q.put(resample_linear(gated, SR, args.samplerate))
                bar = "#" * min(30, int(gate.last_rms * 300))
                state = "PASS owner " if gate.last_keep else "BLOCK      "
                print(f"\r{state} score={gate.last_score:+.3f} thr={args.threshold:.2f} "
                      f"|{bar:<30s}|", end="", flush=True)

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    print("\nGate running. Speak: PASS = your voice goes to Muse, BLOCK = silence.")
    print("Ctrl+C to stop.\n")
    try:
        with sd.InputStream(device=in_dev, samplerate=args.samplerate, channels=1,
                            dtype="float32", blocksize=block, callback=in_cb), \
             sd.OutputStream(device=out_dev, samplerate=args.samplerate, channels=2,
                             dtype="float32", blocksize=block, callback=out_cb):
            while True:
                sd.sleep(500)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        print("\nStopped.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Enroll the owner's voice: record ~50 s from the real mic, save enroll.npz.

Usage (macOS, in this folder):
  python3 enroll_owner.py                 # record from default input device
  python3 enroll_owner.py --input 2       # record from device index 2 (see --list
                                     #   of voiceprint_gate_mac.py)
  python3 enroll_owner.py clip1.wav clip2.wav   # enroll from existing recordings

Speak normally, at your usual distance from the mic you will use with the
gate. A quiet room helps enrollment. Only the averaged 256-number embedding
is stored in enroll.npz -- the recording itself is not kept (unless you pass
--keep-wav). Never commit enroll.npz to git: it is your voiceprint.

First run: macOS asks for microphone permission for your terminal app
(System Settings -> Privacy & Security -> Microphone). Grant it, or the
recording is silence and enrollment will be useless.
"""
import argparse
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import voiceprint_core as core  # noqa: E402

DEFAULT_MODEL = os.path.join(HERE, "models", "voxceleb_resnet34_LM.onnx")
DEFAULT_OUT = os.path.join(HERE, "enroll.npz")


def record(seconds, device, samplerate=48000):
    import sounddevice as sd
    import soundfile as sf

    print(f"Recording {seconds:.0f} s -- speak normally (mix languages if "
          "you use both). Ctrl+C to stop early.")
    audio = sd.rec(int(seconds * samplerate), samplerate=samplerate,
                   channels=1, dtype="float32", device=device)
    try:
        sd.wait()
    except KeyboardInterrupt:
        sd.stop()
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    sf.write(path, audio, samplerate)
    return path


def main():
    ap = argparse.ArgumentParser(description="Enroll owner voiceprint")
    ap.add_argument("wavs", nargs="*", help="existing recordings to enroll from")
    ap.add_argument("--input", type=int, default=None,
                    help="mic device index (default: system default input)")
    ap.add_argument("--seconds", type=float, default=50.0)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--speaker", default="owner")
    ap.add_argument("--keep-wav", action="store_true",
                    help="keep the enrollment recording as enroll.wav")
    args = ap.parse_args()

    if not os.path.exists(args.model):
        raise SystemExit(f"model not found: {args.model}\n"
                         "Download it first -- see models/README.md")
    embedder = core.WeSpeakerEmbedder(args.model)

    tmp = None
    wavs = list(args.wavs)
    if not wavs:
        tmp = record(args.seconds, args.input)
        wavs = [tmp]
    try:
        meta = core.enroll(embedder, wavs, args.out, args.speaker)
    finally:
        if tmp and not args.keep_wav:
            os.unlink(tmp)
        elif tmp:
            os.replace(tmp, os.path.join(HERE, "enroll.wav"))
    print(f"enrolled: {meta}")
    print(f"saved {args.out} -- keep it private, do not commit it to git.")


if __name__ == "__main__":
    main()

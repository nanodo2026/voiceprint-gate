# Voiceprint Gate

**Only your voice reaches your AI. Everyone else in the room becomes silence.**

Voiceprint Gate is a speaker-verification filter for your microphone. It
listens to your real mic, decides every fraction of a second whether the
voice is the enrolled owner, and passes only the owner's speech to a virtual
microphone. Point Muse (or Chrome, or any voice app) at that virtual mic,
and colleagues talking next to you never reach the AI — so it never answers
them, never transcribes them, and never mistakes their words for yours.

Built and owned by **nanodo**. Platforms: **Windows** (VB-CABLE route,
verified live on 2026-12-29: owner's voice `PASS`, another voice `BLOCK`,
and Muse heard only the owner) and **macOS** (BlackHole route, new — same
gate core, not yet verified on real Mac hardware by us; see
[macOS setup](#macos-setup) and please report how it goes).

![Demo: owner PASS, coworker BLOCK, owner PASS](docs/demo.gif)

## Install with one sentence

Don't install it yourself — let your Muse do it. Paste this one sentence
to your Muse:

> **Help me install Voiceprint Gate so only my voice reaches you:
> github.com/nanodo2026/voiceprint-gate**

Your Muse reads [`AGENTS.md`](AGENTS.md) in this repo and deploys it step
by step. You only approve the driver install, reboot/log in once, speak ~50
seconds to enroll your voice, and pick the microphone in Chrome.


## How it works

```
real mic ─► voiceprint gate ─► virtual device (VB-CABLE "CABLE Input" on
              │                        Windows, "BlackHole 2ch" on macOS)
              │                        │
              │ ~1 s lookahead         ▼
              │ score every 0.25 s   "CABLE Output" appears as a microphone
              │ cosine vs enrolled     │
              │ 256-d embedding        ▼
              └─ gain 1 (owner)     Muse / Chrome mic = CABLE Output
                 gain 0 (anyone else)
```

- **Embedder:** WeSpeaker ResNet34-LM (VoxCeleb-trained), ONNX, 256-d
  embedding from 80-dim log-mel fbank (implemented in
  `windows/voiceprint_core.py`, no torchaudio needed).
- **Decision:** cosine similarity ≥ threshold (default **0.35**) = owner.
  In our tests the owner scored ~0.5–0.83 and other voices ≤ ~0.12, so 0.35
  sits mid-gap. Tune with `--threshold` if your room/mic differs.
- **Lookahead:** output is delayed ~1 s so a turn is judged before its first
  syllable is emitted. Without it, onsets get clipped (measured: target
  energy kept 73% without lookahead, 98% with). The ~1 s delay is by design;
  `--lookahead 0.6` trades some onset clipping for less latency.
- **Privacy:** everything runs locally. No audio leaves your machine. The
  enrollment file holds only an averaged 256-number embedding, not a
  recording. It is still your voiceprint — keep it private, never commit it.

## Security

Only the owner's voice can command the AI. A coworker talking next to you,
a TV, or a recording of someone else playing in the room cannot inject
instructions into your Muse — those voices never reach it, so they are
never transcribed and never mistaken for your commands.

- **100% local:** the gate runs on your own PC. Your voice is never
  uploaded, and there is no account and no cloud service in the path.
- **Enrollment stays home:** your voiceprint is 256 numbers in a file on
  your own disk, not a recording. It is still biometric data — keep it
  private and never commit it (the repo's `.gitignore` already blocks it).
- **Honest limits:** this is a gate, not authentication. A recording of
  *your own* voice would pass, simultaneous speech cannot be separated,
  and the ~1 s lookahead delay is the price of judging a turn before its
  first syllable is emitted. For "only I can talk to my AI in a shared
  room", that is the right trade; for proving identity, use real auth.


## Windows setup

### 1. Install VB-CABLE (once)

Download VB-CABLE from <https://vb-audio.com/Cable/>, unzip, right-click
`VBCABLE_Setup_x64.exe` → **Run as administrator** → Install. **Reboot.**
(It is a properly signed driver; no security settings need weakening.)

### 2. Get the model (once)

Download `voxceleb_resnet34_LM.onnx` (~26 MB) and place it in
`windows/models/` — see [`windows/models/README.md`](windows/models/README.md)
for the source and license (CC-BY-4.0, attribution in `NOTICE`).

### 3. Install Python packages (once)

Python 3.11+ from python.org (tick "Add to PATH"), then in the `windows/`
folder:

```
py -m pip install -r requirements.txt
```

### 4. Enroll your voice (once, ~50 seconds)

```
py enroll_owner.py --input <your real mic index>
```

Find the index first with `py voiceprint_gate_win.py --list`. Speak
normally at your usual distance from the mic you will actually use; mix
languages if you speak both. This writes `enroll.npz` next to the script.
(You can also enroll from existing recordings:
`py enroll_owner.py clip1.wav clip2.wav`.)

### 5. Run the gate (every session, keep the window open)

```
py voiceprint_gate_win.py --list                  # find your device indices
py voiceprint_gate_win.py --input 2 --output 6    # indices from YOUR list
```

`--input` = your real mic, `--output` = **CABLE Input**. Always pass both
explicitly: if CABLE Output is your Windows default input, auto-pick will
grab it as the "mic" and the gate will listen to silence (constant `BLOCK`,
score −1.000 — that is the tell).

The window shows live decisions: `PASS owner` = your voice goes through,
`BLOCK` = silenced, with the similarity score. Stop with Ctrl+C. Closing
the window stops the virtual mic feed.

### 6. Select the virtual mic in Muse / Chrome

Chrome: Settings → Privacy and security → Site settings → Microphone →
choose **CABLE Output**. Then talk to Muse as usual; expect ~1 s extra
latency.

> **The naming trap:** in VB-CABLE, **CABLE Input is the playback side**
> (sound is poured *in* there by the gate) and **CABLE Output is the
> microphone side** (apps *record* from it). It reads backwards. Gate output
> = CABLE Input; Muse/Chrome mic = CABLE Output.

## macOS setup

> **Status: new, not yet verified on real Mac hardware by us.** The gate
> core (`voiceprint_core.py`, `gate_stream.py`) is identical to the Windows
> build verified live on 2026-12-29; only the virtual-audio device differs
> (BlackHole instead of VB-CABLE). If anything misbehaves, tell us — see
> [Support / reporting problems](#support--reporting-problems).

### 1. Install BlackHole (once)

BlackHole is a free virtual audio driver by Existential Audio. Either:

```
brew install blackhole-2ch
```

or download the installer from <https://existential.audio/blackhole/>.
Then **log out and back in** (or reboot) so the device appears. Verify in
**Audio MIDI Setup**: **BlackHole 2ch** is listed. Set its sample rate to
48000 Hz there (the gate's default `--samplerate`).

### 2. Get the model (once)

Download `voxceleb_resnet34_LM.onnx` (~26 MB) and place it in
`mac/models/` — see [`mac/models/README.md`](mac/models/README.md)
for the source and license (CC-BY-4.0, attribution in `NOTICE`).

### 3. Install Python packages (once)

Python 3.11+ (python.org or Homebrew), then in the `mac/` folder:

```
python3 -m pip install -r requirements.txt
```

### 4. Enroll your voice (once, ~50 seconds)

```
python3 voiceprint_gate_mac.py --list        # find your real mic index
python3 enroll_owner.py --input <your real mic index>
```

First run, macOS asks for microphone permission for your terminal app
(System Settings → Privacy & Security → Microphone) — grant it, or the
recording is silence. Speak normally at your usual distance from the mic
you will actually use. This writes `enroll.npz` next to the script.

### 5. Run the gate (every session, keep the window open)

```
python3 voiceprint_gate_mac.py --list                  # find device indices
python3 voiceprint_gate_mac.py --input 1 --output 3    # indices from YOUR list
```

`--input` = your real mic, `--output` = **BlackHole 2ch**. Always pass both
explicitly. The app refuses to run if `--input` is BlackHole itself.

The window shows live decisions: `PASS owner` = your voice goes through,
`BLOCK` = silenced, with the similarity score. Stop with Ctrl+C. Closing
the window stops the virtual mic feed.

### 6. Select the virtual mic in Muse / Chrome

Chrome: Settings → Privacy and security → Site settings → Microphone →
choose **BlackHole 2ch**. Then talk to Muse as usual; expect ~1 s extra
latency.

> **The naming trap, macOS edition:** BlackHole uses **one name for both
> sides**. The gate writes to **BlackHole 2ch as an output device**;
> Muse/Chrome records from **BlackHole 2ch as an input device**. Never
> pick BlackHole as the gate's `--input` — the gate would listen to its own
> silent output (constant `BLOCK`, score −1.000 — that is the tell).

## Test it

1. Speak yourself: window shows `PASS`, Muse hears you (~1 s late).
2. Play another person's voice at the mic (or have a colleague talk):
   window shows `BLOCK`, Muse hears silence.
3. Alternate: only you get through.

Offline tests (2026-12-29): in a turn-taking mix the owner's turns kept
88–91% energy, other voices 0.0–0.1%; false accepts 0, false rejects 0.
Same-speaker cosine ~0.76 on an unseen sentence vs ≤0.15 for other speakers.

## Limitations (honest)

- **Simultaneous speech** cannot be separated by a gate: a mixed window
  scores in between and is either passed (leaking the other voice) or
  silenced (losing you). Source separation is a different, heavier model.
- **Short utterances** (<~0.8 s, "mm", "yes") score unreliably; the lookahead
  plus turn-level hold mitigates this.
- **Similar voices** (same gender, similar timbre, family) raise false
  accepts. Raise `--threshold` (e.g. 0.45) if others leak; lower it (0.28)
  if you get blocked, and re-enroll closer to the mic.
- **Channel mismatch:** enroll on the same mic/room type as use.
- **Not authentication:** a recording of your voice passes. This is an
  attention filter, not a lock.
- **Latency:** ~1 s lookahead + inference. Fine for talking to an AI;
  noticeable in fast human back-and-forth.
- Phones cannot use this route (no system-wide virtual mics on iOS/Android);
  there the gate would have to live in headset hardware. A driver-level
  Windows APO version (filters the real mic for every app, no device
  switching) is sketched in `windows/apo-skeleton/`; it needs code signing.

## Repository layout

- `windows/voiceprint_gate_win.py` — live gate app (WASAPI via sounddevice)
- `windows/enroll_owner.py` — record ~50 s, build your `enroll.npz`
- `windows/voiceprint_core.py` — fbank, embedder, enroll/gate/score CLI
- `windows/gate_stream.py` — streaming gate logic (lookahead ring buffer)
- `windows/apo-skeleton/` — future driver-level version (unsigned skeleton)
- `mac/voiceprint_gate_mac.py` — live gate app for macOS (BlackHole route)
- `mac/enroll_owner.py` — record ~50 s, build your `enroll.npz`
- `mac/voiceprint_core.py`, `mac/gate_stream.py` — same core as Windows
- `voiceprint_gate.py` — same core for Linux/offline file gating
  (`enroll` / `gate` / `score` subcommands)


## Support / reporting problems

Something not working? We want to hear about it — especially on macOS,
where the route is new. Two ways to reach us:

- **GitHub Issues:** <https://github.com/nanodo2026/voiceprint-gate/issues>
- **Email:** nanodo2026@gmail.com (nanodo) or frankchaohui@gmail.com
  (Frank Zhou) — also the address for cooperation / licensing / integration.

To debug fast, include:

1. OS and version (e.g. Windows 11 23H2, macOS 15.2) and how you installed
   (one-sentence via Muse, or manual).
2. The full `--list` output (`py voiceprint_gate_win.py --list` on Windows,
   `python3 voiceprint_gate_mac.py --list` on macOS) and the exact command
   you ran.
3. What the gate window showed: `PASS`/`BLOCK` lines with scores while you
   spoke, and while another voice spoke. (Constant `BLOCK`, score −1.000
   while you speak = wrong mic selected — see the naming trap above.)
4. Which mic/headset, and which app you pointed at the virtual mic.

**Never send voice recordings or your `enroll.npz`** — that file is your
voiceprint. Scores and device lists are enough; we will never ask for the
enrollment file or a password.

## Ownership & license

Copyright 2026 nanodo. Open source under the
[Apache License 2.0](LICENSE) — use it, modify it, ship it; keep the
copyright and license notices.

Voiceprint Gate is from **nanodo**, makers of **MNV (Muse Nanodo Video)** —
nanodo hardware that gives your Muse eyes. This gate is free and open;
if you want your Muse to see as well as hear only you, talk to us below.

The speaker-embedding model is **not** part of this repository: it is
WeSpeaker ResNet34-LM by the WeSpeaker project, licensed CC-BY-4.0 — see
`NOTICE` and `windows/models/README.md`. VB-CABLE is a third-party product
of VB-Audio and BlackHole is a third-party product of Existential Audio;
download each from its vendor.

## Contact

For cooperation, licensing, or integration inquiries (support:
see [Support / reporting problems](#support--reporting-problems) above):

- nanodo: nanodo2026@gmail.com
- Frank Zhou: frankchaohui@gmail.com

# AGENTS.md — Voiceprint Gate deployment instructions for the user's Muse

You are the user's Muse. The user pasted one sentence asking you to install
Voiceprint Gate. Do the whole installation yourself, step by step, verifying
each step before moving on. The user should only have to: approve installs,
reboot once, speak for ~50 seconds to enroll, and click the microphone choice
in Chrome. Everything else is yours.

What this product does, in one line to tell the user first:
"Only your voice will reach me. Everyone else in the room becomes silence."

Ownership: nanodo. Contact: nanodo2026@gmail.com / Frank Zhou
frankchaohui@gmail.com. Repository: https://github.com/nanodo2026/voiceprint-gate

## Ground rules

- **Never handle passwords.** If Windows/macOS asks for an admin password
  or a sign-in, stop and let the user type it. Never ask them to tell you a
  password, code, or credential.
- **Verify every step.** Never say "done" for a step you have not
  checked (command output, device list, PASS/BLOCK on screen).
- **One step at a time.** Tell the user what is happening now, in plain
  language. If they need to click something, name the exact button.
- **Local only.** The gate runs entirely on the user's computer. No audio
  is uploaded. The enrollment file (`enroll.npz`) is the user's voiceprint —
  never upload, commit, or send it anywhere.
- **Platforms: Windows and macOS.** Windows uses the VB-CABLE route
  (verified live 2026-12-29); macOS uses the BlackHole route (new, same
  gate core, not yet verified on real Mac hardware by the authors — say so
  honestly and verify PASS/BLOCK together in Step 8). If the user is on
  Linux/phone, say so honestly: no system-wide virtual mic route there
  yet; do not improvise a fake install.

## Step 0 — Get the code

Clone or download this repository to a folder the user can find again
(e.g. `Documents\voiceprint-gate`). Read `README.md` in full before
installing anything. **Detect the OS first** and follow that branch:
Windows → `windows/` folder, `py` commands; macOS → `mac/` folder,
`python3` commands. Confirm Python 3.11+ is present (`py --version` /
`python3 --version`); if not, guide the user to python.org (on Windows,
tick "Add to PATH").

## Step 1 — VB-CABLE (virtual cable, once)

1. Download VB-CABLE from https://vb-audio.com/Cable/ (official site only).
2. Unzip, right-click `VBCABLE_Setup_x64.exe` → **Run as administrator** →
   Install. The user approves the UAC prompt themselves.
3. **Reboot the PC.** This is required; the devices do not appear before it.
4. After reboot, verify: Windows Settings → System → Sound shows
   **CABLE Input** (output/playback list) and **CABLE Output** (input/
   microphone list). If they are missing, the install did not take —
   redo step 1 before continuing.

> **The naming trap — warn the user explicitly:** in VB-CABLE,
> **CABLE Input is the playback side** (the gate pours sound *in* there)
> and **CABLE Output is the microphone side** (apps *record* from it).
> It reads backwards. Gate output = CABLE Input. Muse/Chrome mic =
> CABLE Output. Getting this backwards is the #1 setup failure.

## Step 2 — Model (once)

Download `voxceleb_resnet34_LM.onnx` (~26 MB, WeSpeaker ResNet34-LM,
CC-BY-4.0) from the source in `windows/models/README.md` and place it in
`windows/models/`. Verify the file exists and is ~26 MB, not a few KB
(a small file means an HTML error page was saved instead).

## Step 3 — Python packages (once)

In the `windows/` folder:

```
py -m pip install -r requirements.txt
```

Warnings during install are usually fine; an error exit is not. Verify by
running the device list in step 4 — if it runs, the packages are in.

## Step 4 — Find the real microphone

```
py voiceprint_gate_win.py --list
```

From the list, identify with the user:
- **Real mic** = their actual microphone/headset (e.g. "Microphone Array",
  headset name). Note its index.
- **CABLE Input** index (output side).
- **CABLE Output** must NEVER be chosen as the gate's input.

If CABLE devices are absent from the list, go back to Step 1 (install or
reboot missing). Do not continue.

## Step 5 — Enroll the owner's voice (~50 seconds)

```
py enroll_owner.py --input <real mic index>
```

Tell the user: speak normally, at the usual distance from the mic they
will actually use, mixing languages if they speak both. This writes
`enroll.npz`. Verify the file was created. Remind them it is their
voiceprint and stays on this PC.

## Step 6 — Run the gate (every session)

```
py voiceprint_gate_win.py --input <real mic index> --output <CABLE Input index>
```

Always pass both indices explicitly. Never rely on auto-pick: if CABLE
Output is the Windows default input, auto-pick grabs it as the "mic" and
the gate listens to silence.

**Failure tell:** constant `BLOCK` with score **−1.000** while the user is
speaking = wrong mic (the gate is listening to CABLE Output silence).
Stop with Ctrl+C, re-check `--list`, rerun with the real mic index.

The window must stay open while talking to Muse. Closing it stops the
virtual mic feed. Tell the user this plainly.

## Step 7 — Point Muse / Chrome at the virtual mic

Chrome: Settings → Privacy and security → Site settings → Microphone →
choose **CABLE Output**. (Output, not Input — the naming trap again.)
The user clicks this themselves; walk them to it one menu at a time.

## macOS branch (Steps 1–7, macOS version)

Same shape as Windows, different virtual device. Do these instead of
Steps 1–7 above, then rejoin at Step 8.

### M1 — BlackHole (virtual audio, once)

1. Install: `brew install blackhole-2ch`, or the installer from
   https://existential.audio/blackhole/ (official site only). The user
   approves any admin prompt themselves.
2. **Log out and back in** (or reboot) so the device appears.
3. Verify: **Audio MIDI Setup** lists **BlackHole 2ch**; set its sample
   rate to 48000 Hz. If it is missing, the install did not take — redo M1.

> **The naming trap, macOS edition — warn the user explicitly:** BlackHole
> uses **one name for both sides**. The gate writes to **BlackHole 2ch as
> an output device**; Muse/Chrome records from **BlackHole 2ch as an input
> device**. Never pick BlackHole as the gate's `--input` — the gate would
> listen to its own silent output (constant `BLOCK`, score −1.000).

### M2 — Model (once)

Download `voxceleb_resnet34_LM.onnx` (~26 MB) from the source in
`mac/models/README.md` and place it in `mac/models/`. Verify ~26 MB, not
a few KB.

### M3 — Python packages (once)

In the `mac/` folder: `python3 -m pip install -r requirements.txt`.
Verify by running the device list in M4.

### M4 — Find the real microphone

```
python3 voiceprint_gate_mac.py --list
```

Identify with the user: **real mic** index (their actual mic/headset,
never BlackHole) and **BlackHole 2ch** index (output side). If BlackHole
is absent, go back to M1. Do not continue.

### M5 — Enroll the owner's voice (~50 seconds)

```
python3 enroll_owner.py --input <real mic index>
```

macOS will ask for microphone permission for the terminal app (System
Settings → Privacy & Security → Microphone) — the user grants it
themselves; without it the recording is silence. Speak normally at the
usual distance. Verify `enroll.npz` was created; it stays on this Mac.

### M6 — Run the gate (every session)

```
python3 voiceprint_gate_mac.py --input <real mic index> --output <BlackHole index>
```

Always pass both indices explicitly (the app refuses BlackHole as
`--input`). **Failure tell:** constant `BLOCK`, score **−1.000** while the
user speaks = wrong mic or missing mic permission. The window must stay
open while talking to Muse.

### M7 — Point Muse / Chrome at the virtual mic

Chrome: Settings → Privacy and security → Site settings → Microphone →
choose **BlackHole 2ch**. The user clicks this themselves.

Then continue at Step 8 (verify together). Remember the macOS route is
new: if PASS/BLOCK does not behave, do not claim success — collect the
`--list` output, macOS version, and scores, and help the user report it
(GitHub Issues or nanodo2026@gmail.com; never send recordings or
`enroll.npz`).


## Step 8 — Verify together (do not skip)

1. User speaks: gate window shows `PASS owner` with a score, and you
   (Muse) hear them, ~1 second late. The ~1 s delay is by design
   (lookahead, so other voices never leak their first syllable).
2. Another voice at the mic (colleague, or a video of someone speaking):
   window shows `BLOCK`, you hear silence.
3. Alternate once more. Only then say it works.

Tuning if needed: owner blocked → lower `--threshold` (e.g. 0.28) and/or
re-enroll closer to the mic. Others leaking → raise it (e.g. 0.45).

## Honest limitations — tell the user before they rely on it

- ~1 s extra latency, by design.
- Two people speaking at the same time cannot be separated; that stretch
  is passed or silenced whole.
- Very short utterances ("mm", "yes") score unreliably.
- Similar voices (family, same timbre) can leak; threshold tuning helps.
- This is an attention filter, not authentication: a recording of the
  owner's voice passes.
- Enroll on the same mic/room type as daily use.

## If something fails

Report exactly which step, the exact command, and the exact output/error.
Do not guess past a failure, do not reinstall blindly, and do not claim
success from a step you could not verify. Help the user report it with:
OS + version, the full `--list` output, the exact command run, and the
PASS/BLOCK scores seen — via GitHub Issues
(https://github.com/nanodo2026/voiceprint-gate/issues) or email to
nanodo2026@gmail.com / frankchaohui@gmail.com. **Never** attach voice
recordings or `enroll.npz` to a report; nobody legitimate will ask for
them, or for a password.

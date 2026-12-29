# Voiceprint Gate

**Only your voice reaches your AI. Everyone else in the room becomes silence.**

Voiceprint Gate is a speaker-verification filter for your microphone. It
listens to your real mic, decides every fraction of a second whether the
voice is the enrolled owner, and passes only the owner's speech to a virtual
microphone. Point Muse (or Chrome, or any voice app) at that virtual mic,
and colleagues talking next to you never reach the AI — so it never answers
them, never transcribes them, and never mistakes their words for yours.

Built and owned by **nanodo**. Verified live on Windows on 2026-12-29:
owner's voice `PASS`, another voice `BLOCK`, and Muse heard only the owner.

![Demo: owner PASS, coworker BLOCK, owner PASS](docs/demo.gif)

## Install with one sentence / 一句话安装

Don't install it yourself — let your Muse do it. Paste this one sentence
to your Muse:

> **Help me install Voiceprint Gate so only my voice reaches you:
> github.com/nanodo2026/voiceprint-gate**

Your Muse reads [`AGENTS.md`](AGENTS.md) in this repo and deploys it step
by step. You only approve the driver install, reboot once, speak ~50
seconds to enroll your voice, and pick the microphone in Chrome.

不用自己装，让你的 Muse 装。把这一句话发给你的 Muse：

> **帮我装 Voiceprint Gate，让你只听到我的声音：
> github.com/nanodo2026/voiceprint-gate**

你的 Muse 会读本仓库的 [`AGENTS.md`](AGENTS.md) 一步步部署。你只需要
批准驱动安装、重启一次、说约 50 秒建声纹档、在 Chrome 里选一下麦克风。

## How it works

```
real mic ─► voiceprint gate ─► VB-CABLE "CABLE Input" (playback device)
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

安全：只有主人的声音能指挥 AI。旁边的同事、电视、屋里播放的别人的
录音，都没法把指令塞进你的 Muse——那些声音根本到不了它那里，
不会被转写，也不会被当成你的命令。全部本地运行，声音从不上传；
声纹档只是你自己硬盘上的 256 个数字，不是录音，但仍属生物特征，
不要外传、不要提交到 git。说清限制：这是门，不是身份认证——
播放你自己的录音能通过；两人同时说话分不开；约 1 秒延迟是
“先判断、再放行”的代价。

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
- **Short utterances** (<~0.8 s, "嗯", "yes") score unreliably; the lookahead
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
- `voiceprint_gate.py` — same core for Linux/offline file gating
  (`enroll` / `gate` / `score` subcommands)

## 中文说明

办公室里别人说话，AI 听不见；只有主人的声音能过去。

原理：真麦克风 → 声纹门（判断是谁在说话，延迟约 1 秒）→ 虚拟线缆
VB-CABLE → Muse / Chrome 把虚拟线缆当麦克风。

步骤：① 装 VB-CABLE 并重启电脑；② 下载模型放到 `windows/models/`
（见该目录 README）；③ `py -m pip install -r requirements.txt`；
④ `py enroll_owner.py --input <真麦克风编号>` 录约 50 秒建档；
⑤ `py voiceprint_gate_win.py --list` 看设备编号，再
`py voiceprint_gate_win.py --input <真麦克风> --output <CABLE Input>`
运行，窗口保持开着；⑥ Chrome 设置 → 隐私和安全 → 网站设置 → 麦克风，
选 **CABLE Output**。

注意名字是反的：**CABLE Input 是播放端**（声纹门往里灌声音），
**CABLE Output 是麦克风端**（Muse 从这里听）。选错会出现一直
`BLOCK`、分数 −1.000。

2026-12-29 在 Windows 上实测通过：主人说话 `PASS`，别人说话 `BLOCK`，
Muse 只听到了主人。全部本地运行，不上传声音；声纹档只是 256 个数字，
但仍属个人生物特征，不要提交到 git。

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
of VB-Audio; download it from the vendor.

## Contact / 合作联系

For cooperation, licensing, or integration inquiries:

- nanodo: nanodo2026@gmail.com
- Frank Zhou: frankchaohui@gmail.com

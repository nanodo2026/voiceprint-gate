# APO skeleton — driver-level route (NOT installable today)

Goal: hang the voiceprint gate on the real microphone as a Windows
Audio Processing Object (APO), so every app automatically gets gated
audio with no virtual cable and no mic switching. This is what the owner
described as "a filter at the driver level".

## Honest status

- `VoiceprintGateAPO.cpp/.h` here is a **source skeleton only**: the COM
  APO interfaces and the ring-buffer/gain logic shape, with the ONNX
  scoring call marked as a TODO bridge to a user-mode helper process
  (APOProcess runs in audiodg.exe on a real-time thread; it must not
  block, allocate, or run a 200 ms neural net inline — the known pattern
  is: APO copies samples to shared memory, a helper process scores,
  gain decision comes back; see e.g. open-source APO denoisers).
- It has **not been compiled** (no Windows/WDK in the sandbox) and
  **cannot be installed unsigned** on a user's PC in any supportable way:
  APOs must be code-signed and registered via INF; Windows protected
  audio (audiodg) rejects unsigned APOs unless protected-audio checks
  are weakened in the registry, which we will not ask users to do.
- Real path to ship: EV code-signing certificate + Microsoft attestation
  / WHQL signing for the driver package, INF registering the APO as an
  endpoint effect (PKEY_CompositeFX_EndpointEffectClsid) on the mic,
  installer with admin rights, test on clean Win10/11 machines.
  That is a productization project (cert cost + Microsoft submission),
  not a prototype step.

## Why virtual cable first

VB-CABLE is already signed. The user-mode app in `../` proves the exact
same gate logic, threshold, and latency on a real enrolled voice today.
If the office test passes, APO packaging is worth the signing effort;
the algorithm does not change between the two routes.

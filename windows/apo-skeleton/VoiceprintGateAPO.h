// VoiceprintGateAPO.h — SKELETON ONLY, not compiled, not signed, not installable.
// See README.md in this folder for the signing blocker and shipping path.
//
// Design: endpoint-effect APO on the real mic. APOProcess (real-time,
// audiodg.exe) only copies samples into a shared-memory ring and applies
// a gain decided by a user-mode helper running the WeSpeaker ONNX model
// (same model/threshold as ../gate_stream.py). Output delayed ~1 s so a
// turn is judged before its first syllable is emitted.
#pragma once
#include <windows.h>
#include <mmdeviceapi.h>
#include <audioenginebaseapo.h>
#include <baseaudioprocessingobject.h>

class CVoiceprintGateAPO
    : public CBaseAudioProcessingObject,
      public IAudioSystemEffects2 {
public:
    CVoiceprintGateAPO();
    // IAudioProcessingObjectRT — real-time path: no allocation, no blocking,
    // no inference. Ring-buffer in, delayed gated audio out.
    STDMETHOD(APOProcess)(UINT32 u32NumInputConnections,
                          APO_CONNECTION_PROPERTY** ppInputConnections,
                          UINT32 u32NumOutputConnections,
                          APO_CONNECTION_PROPERTY** ppOutputConnections) override;
    STDMETHOD(LockForProcess)(UINT32 u32NumInputConnections,
                              APO_CONNECTION_DESCRIPTOR** ppInputConnections,
                              UINT32 u32NumOutputConnections,
                              APO_CONNECTION_DESCRIPTOR** ppOutputConnections) override;
    STDMETHOD(UnlockForProcess)() override;
    // IAudioSystemEffects2
    STDMETHOD(GetEffectsList)(LPGUID* ppEffectsIds, UINT* pcEffects,
                              HANDLE hEvent) override;

private:
    // TODO(helper bridge): shared-memory ring to user-mode scorer process.
    // Scorer writes: float lastScore; BOOL keep; (updated every 250 ms)
    // APO reads keep -> target gain 1/0 with 30 ms ramp, 1 s delay line.
    float m_gain = 0.0f;
    UINT32 m_sampleRate = 48000;
    UINT32 m_channels = 1;
};

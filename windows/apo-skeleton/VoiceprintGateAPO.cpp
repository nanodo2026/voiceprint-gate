// VoiceprintGateAPO.cpp — SKELETON ONLY. See README.md (signing blocker).
#include "VoiceprintGateAPO.h"

// TODO: COM class factory + DllRegisterServer, INF registering this APO
// as endpoint effect on the target mic endpoint
// (PKEY_CompositeFX_EndpointEffectClsid), EV cert + Microsoft attestation
// signing. None of that exists yet; do not try to install this unsigned.

CVoiceprintGateAPO::CVoiceprintGateAPO() {}

STDMETHODIMP CVoiceprintGateAPO::LockForProcess(
    UINT32, APO_CONNECTION_DESCRIPTOR** ppIn,
    UINT32, APO_CONNECTION_DESCRIPTOR**) {
    if (ppIn && ppIn[0] && ppIn[0]->pFormat) {
        m_sampleRate = ppIn[0]->pFormat->nSamplesPerSec;
        m_channels = ppIn[0]->pFormat->nChannels;
    }
    // TODO: open shared-memory ring to helper scorer; allocate 1 s delay line.
    return S_OK;
}

STDMETHODIMP CVoiceprintGateAPO::UnlockForProcess() { return S_OK; }

STDMETHODIMP CVoiceprintGateAPO::APOProcess(
    UINT32, APO_CONNECTION_PROPERTY** ppIn,
    UINT32, APO_CONNECTION_PROPERTY** ppOut) {
    // Real-time: copy input -> ring (helper scores trailing 1.5 s window
    // every 250 ms vs enrolled embedding, threshold 0.35);
    // emit audio from 1 s ago * gain(keep ? 1 : 0, 30 ms ramp).
    // Placeholder below is pass-through so the shape is clear.
    if (!ppIn || !ppOut || !ppIn[0] || !ppOut[0]) return;
    UINT32 frames = ppIn[0]->u32ValidFrameCount;
    float* in = reinterpret_cast<float*>(ppIn[0]->pBuffer);
    float* out = reinterpret_cast<float*>(ppOut[0]->pBuffer);
    for (UINT32 i = 0; i < frames * m_channels; ++i) out[i] = in[i] * m_gain;
    ppOut[0]->u32ValidFrameCount = frames;
    ppOut[0]->u32BufferFlags = BUFFER_VALID;
}

STDMETHODIMP CVoiceprintGateAPO::GetEffectsList(LPGUID* ppIds, UINT* pc, HANDLE) {
    if (!ppIds || !pc) return E_POINTER;
    *ppIds = nullptr; *pc = 0;  // TODO: publish effect GUID once registered
    return S_OK;
}

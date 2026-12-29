// gc_preset_report.h - makes the MPC's on-screen knobs follow a preset picked in its PRESET menu.
// The master copy lives in GreasyCratez-Handbook/shared/; each plugin carries a copy in src/. Change the master, then copy.
//
// The bug (Lost Habits issue #1, MPC Live II, fixed in 0.2.3, 2026-12-12): Akai's SDK applies a program
// (effSetProgram -> Plugin::setProgram) by writing every parameter, but never tells the host. The MPC keeps its own
// copy of each knob, so the sound changed and the knobs stayed where they were.
//
// Use: include this after mpc_plugin.h and end the plugin with GC_PLUGIN_ENTRY(MyPlugin) instead of
// MPC_PLUGIN_ENTRY(MyPlugin). Nothing else changes, and it builds against Akai's stock SDK.
//
// How: a pick only marks the knobs it moved. When no other pick has come for kSettleMs, the next audio blocks report those
// with audioMasterAutomate, at most kPerBlock a block, then ask once for audioMasterUpdateDisplay. Until 2026-12-28 every knob
// was reported after every pick, 48 a block: crackles in Paint98 (2488 parameters), and suspected in Saxz issue #1 (a freeze on
// an MPC Live II while flipping through presets). A knob the plugin itself moves between the pick and the report (panel lights,
// a value put back by the plugin's own dispatcher) is reported too. A plugin may keep display-only parameters out of it with a
// public   bool presetReportSkips(int index) const   (Paint98's canvas). Deliberate limits:
//   * nothing is called from inside the host's own effSetProgram call, nor from a thread of ours;
//   * no report for a pick in the 2 s after effOpen or a state load: the MPC picks program 0 by itself then and
//     draws the screen from scratch, and a report could disturb a project that is loading. A load also cancels a report;
//   * only a program pick is reported, never a value the host wrote (Q-Links and automation would fight it).
// This is the one exception to the house rule "no host notifications in process()": a short burst after a user's pick.
//
// SPDX-License-Identifier: MIT
#ifndef GC_PRESET_REPORT_H
#define GC_PRESET_REPORT_H

#include "mpc_plugin.h"

#include <atomic>
#include <chrono>
#include <cstdint>
#include <memory>

namespace gc {

// presetReportSkips(i) if the plugin has one, else false.
template <class P> auto isSkipped(const P& p, int i, int) -> decltype((bool)p.presetReportSkips(i)) { return p.presetReportSkips(i); }
template <class P> bool isSkipped(const P&, int, long) { return false; }

template <class PluginClass>
class PresetReporting final : public PluginClass
{
public:
    static constexpr int kPerBlock = 8;
    static constexpr int kSettleMs = 150;       // flipping through a list reports once, at the end
    static constexpr int64_t kQuietMs = 2000;

    PresetReporting() : knobs_(new Knob[(size_t)this->numParams()]) {}

    void process(mpc::ProcessContext& ctx) override
    {
        if (cancel_.exchange(false, std::memory_order_acq_rel))
        {
            next_ = -1;
            for (int i = 0; i < this->numParams(); ++i) knobs_[(size_t)i].moved.store(false, std::memory_order_relaxed);
            waiting_.store(false, std::memory_order_release);
        }
        if (picked_.exchange(false, std::memory_order_acq_rel)) { next_ = 0; wait_ = (int)(ctx.sampleRate * kSettleMs / 1000); }
        if (next_ >= 0) { if (wait_ > 0) wait_ -= ctx.numFrames; else reportSome(); }
        PluginClass::process(ctx);
    }

    // Host's thread, around the SDK's handling of the opcode: what the knobs were, then which ones moved.
    void beforePick()
    {
        const bool waiting = waiting_.load(std::memory_order_acquire);
        for (int i = 0; i < this->numParams(); ++i)
        {
            Knob& k = knobs_[(size_t)i];
            k.before = this->getNormalised(i);
            // moved by the plugin since the last pick, which has not been reported yet
            if (waiting && k.before != k.after.load(std::memory_order_relaxed)) k.moved.store(true, std::memory_order_relaxed);
        }
    }
    void programPicked()
    {
        if (nowMs() < quietUntilMs_.load(std::memory_order_relaxed)) return;
        for (int i = 0; i < this->numParams(); ++i)
        {
            Knob& k = knobs_[(size_t)i];
            const float now = this->getNormalised(i);
            k.after.store(now, std::memory_order_relaxed);
            if (now != k.before) k.moved.store(true, std::memory_order_relaxed);
        }
        waiting_.store(true, std::memory_order_release);
        picked_.store(true, std::memory_order_release);
    }
    void hush()
    {
        quietUntilMs_.store(nowMs() + kQuietMs, std::memory_order_relaxed);
        picked_.store(false, std::memory_order_release);
        cancel_.store(true, std::memory_order_release);
    }

    static VstIntPtr dispatcher(AEffect* e, VstInt32 opcode, VstInt32 index, VstIntPtr value, void* ptr, float opt)
    {
        auto* p = (e != nullptr && e->object != nullptr)
                      ? static_cast<PresetReporting*>(static_cast<mpc::Plugin*>(e->object)) : nullptr;
        const bool pick = p != nullptr && opcode == effSetProgram && value >= 0 && value < p->numPrograms();
        if (pick) p->beforePick();
        const VstIntPtr r = mpc::detail::dispatcher(e, opcode, index, value, ptr, opt);
        // effClose has deleted p by now: only the opcodes named here may touch it
        if (pick) p->programPicked();
        if (p != nullptr && (opcode == effOpen || opcode == effSetChunk)) p->hush();
        return r;
    }

    static AEffect* create(audioMasterCallback host)
    {
        if (host != nullptr && host(nullptr, audioMasterVersion, 0, 0, nullptr, 0.0f) == 0)
            return nullptr;   // host is VST1 only
        AEffect* e = mpc::detail::createEffect(new PresetReporting(), host);
        if (e != nullptr) e->dispatcher = &PresetReporting::dispatcher;
        return e;
    }

private:
    static int64_t nowMs()
    {
        return std::chrono::duration_cast<std::chrono::milliseconds>(
                   std::chrono::steady_clock::now().time_since_epoch()).count();
    }

    struct Knob
    {
        float before = 0.0f;                    // host's thread
        std::atomic<float> after{ 0.0f };       // as the last pick left it
        std::atomic<bool> moved{ false };
    };

    void reportSome()   // audio thread
    {
        const int n = this->numParams();
        for (int sent = 0; sent < kPerBlock && next_ < n; ++next_)
        {
            Knob& k = knobs_[(size_t)next_];
            const bool moved = k.moved.exchange(false, std::memory_order_relaxed);
            if (!moved && this->getNormalised(next_) == k.after.load(std::memory_order_relaxed)) continue;
            if (gc::isSkipped(static_cast<const PluginClass&>(*this), next_, 0)) continue;
            this->notifyHostParameterChanged(next_); ++sent;
        }
        if (next_ >= n) { next_ = -1; waiting_.store(false, std::memory_order_release); this->requestDisplayUpdate(); }
    }

    int next_ = -1, wait_ = 0;                  // audio thread: the next parameter to look at, -1 = idle; samples until it may
    std::unique_ptr<Knob[]> knobs_;
    std::atomic<bool> waiting_{ false };        // a pick has not been fully reported yet
    std::atomic<bool> picked_{ false }, cancel_{ false };
    std::atomic<int64_t> quietUntilMs_{ nowMs() + kQuietMs };
};

}  // namespace gc

#ifndef GC_PLUGIN_ENTRY   // a test that includes the plugin's .cpp may define its own empty one first
  #if defined(__APPLE__)
    #define GC_PLUGIN_ENTRY(PluginClass)                                                                             \
      extern "C" MPC_EXPORT AEffect* VSTPluginMain(audioMasterCallback host)                                         \
      { return gc::PresetReporting<PluginClass>::create(host); }                                                     \
      extern "C" MPC_EXPORT AEffect* main_macho(audioMasterCallback host) { return VSTPluginMain(host); }
  #else
    #define GC_PLUGIN_ENTRY(PluginClass)                                                                             \
      extern "C" MPC_EXPORT AEffect* VSTPluginMain(audioMasterCallback host)                                         \
      { return gc::PresetReporting<PluginClass>::create(host); }
  #endif
#endif

#endif  // GC_PRESET_REPORT_H

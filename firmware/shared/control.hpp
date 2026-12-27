#pragma once
#include "board_profile.hpp"

namespace esu {
// No Arduino/ROS dependencies. Caller serializes access; only the control task
// writes GPIO. Unsigned subtraction intentionally handles millis() rollover.
struct Controller {
    bool connected = false, armed = false;
    bool took_over = false; // Set by the sample() in which a pedal ended autonomous control.
    // Set with took_over when the takeover opened no computer output (pedal pressed
    // on the channel the computer already held, or armed with nothing commanded):
    // the caller still reports the hand-over with an unchanged-state message.
    bool takeover_unchanged = false;
    bool raw[4] = {}, sensed[4] = {}, command[4] = {};
    bool desired[4] = {};   // relay request before the computer interlock
    bool effective[4] = {}; // coil drive only on direct-wired boards
    // Per-sample output edges and who caused them: 0 pedal, 1 computer, 3 takeover.
    bool edge[4] = {};
    uint8_t edge_source[4] = {}, cause[4] = {};
    bool released_before = false;
    uint32_t raw_since[4] = {}, renewed[4] = {}, last_release = 0;

#if ESU_SUPERVISED
    bool ready = false, qualifying = false, fault = false;
    bool sense_valid = false, require_drop = false;
    uint8_t manual_bits() const {
        uint8_t result = 0;
        if (pedal_connected && sense_valid)
            for (unsigned i = 0; i < channel_count; ++i) result |= unsigned(sensed[i]) << i;
        return result;
    }
    uint8_t contacts = 0; // Auxiliary NO contacts only, never generator state.
    uint32_t quiet_since = 0, drive_changed[4] = {};

    void supervise(bool permit, uint8_t feedback, uint32_t now) {
        contacts = feedback;
        for (unsigned i = 0; i < channel_count; ++i) {
            const bool closed = (contacts & (1u << i)) != 0;
            if (closed != effective[i] && uint32_t(now - drive_changed[i]) >= feedback_ms)
                fault = true;
        }
        if (contacts & (contacts - 1)) fault = true;
        bool pressed = false, down = false;
        for (unsigned i = 0; i < channel_count; ++i) {
            down |= raw[i];
            pressed |= raw[i] || sensed[i];
        }
        // A press must drop the hardware latch. A stuck-high readback
        // cannot substitute for a fresh low-to-high transition.
        if (!permit) require_drop = false;
        else if (down || !sense_valid) require_drop = true;
        if (fault || !permit || !sense_valid || pressed || require_drop) {
            ready = qualifying = false;
        } else if (!ready) {
            if (contacts) qualifying = false;
            else if (!qualifying) { quiet_since = now; qualifying = true; }
            else if (uint32_t(now - quiet_since) >= settle_ms) ready = true;
        }
        if (!ready) disarm();
    }
#endif

    void disarm() {
        armed = false;
        for (unsigned i = 0; i < channel_count; ++i) command[i] = false;
    }
    void set_connected(bool value) {
        if (!value || value != connected) disarm();
        connected = value;
    }
    void expire(uint32_t now) {
        for (unsigned i = 0; i < channel_count; ++i)
            if (command[i] && uint32_t(now - renewed[i]) >= lease_ms) {
                disarm();
                break;
            }
    }
    bool arm(bool value) {
        if (!value) { disarm(); return true; }
        if (!connected) return false;
#if ESU_SUPERVISED
        if (!ready || contacts || state_bits()) return false;
#endif
        for (unsigned i = 0; i < channel_count; ++i)
            if (raw[i] || sensed[i] || command[i]) return false;
        armed = true;
        return true;
    }
    bool request(unsigned i, bool on, uint32_t now) {
        if (i >= channel_count) return false;
        expire(now); // A late renewal must not revive an expired command.
        if (!on) { command[i] = false; return true; }
        if (!armed || !connected) return false;
#if ESU_SUPERVISED
        if (!ready) return false;
        for (unsigned j = 0; j < channel_count; ++j)
            if (raw[j] || sensed[j] || (j != i && (command[j] || effective[j] || (contacts & (1u << j)))))
                return false;
#endif
        command[i] = true;
        renewed[i] = now;
        return true;
    }
#if ESU_SUPERVISED
    void sample(const bool inputs[4], uint32_t now, bool permit, uint8_t feedback, bool valid = true) {
        const uint8_t before = state_bits();
        sense_valid = valid;
#else
    void sample(const bool inputs[4], uint32_t now) {
#endif
        took_over = false;
        takeover_unchanged = false;
        expire(now);
        bool sensed_changed[4] = {};
        for (unsigned i = 0; i < channel_count; ++i) {
#if ESU_SUPERVISED
            // Inhibit on the first sample, even in a standalone build.
            const bool input = valid && inputs[i];
            const bool immediate = input || !valid;
#else
            const bool input = pedal_connected && inputs[i];
            const bool immediate = false;
#endif
            if (input != raw[i]) { raw[i] = input; raw_since[i] = now; }
            if ((immediate || uint32_t(now - raw_since[i]) >= debounce_ms) && sensed[i] != raw[i]) {
                sensed[i] = raw[i];
                sensed_changed[i] = true;
            }
        }
#if ESU_SUPERVISED
        for (unsigned i = 0; i < channel_count; ++i)
            took_over |= armed && raw[i];
        supervise(permit, feedback, now);
#else
        // Manual priority: a debounced pedal press ends autonomous control on
        // every channel. Re-entering it needs a deliberate re-arm (pedals released).
        for (unsigned i = 0; i < channel_count; ++i)
            if (sensed[i] && armed) { disarm(); took_over = true; break; }
#endif
        for (unsigned i = 0; i < channel_count; ++i) {
#if ESU_SUPERVISED
            const bool want = ready && command[i]; // Manual path is copper.
#else
            const bool want = sensed[i] || command[i];
#endif
            if (want != desired[i]) {
                desired[i] = want;
                cause[i] = sensed_changed[i] ? 0 : took_over ? 3 : 1;
            }
            edge[i] = false;
        }
        // Break-before-make: open outputs first. A closing output waits until no
        // output has opened within interlock_ms, i.e. the next 10 ms cycle, for computer outputs.
        // The controller cannot delay or interlock a physical pedal closure.
        bool takeover_edge = false;
        for (unsigned i = 0; i < channel_count; ++i)
            if (effective[i] && !desired[i]) {
                effective[i] = false;
                edge[i] = true; edge_source[i] = cause[i];
                takeover_edge = takeover_edge || cause[i] == 3;
                last_release = now; released_before = true;
            }
        bool interlocked = released_before && uint32_t(now - last_release) < interlock_ms;
#if ESU_SUPERVISED
        interlocked = interlocked || contacts != 0;
#endif
        for (unsigned i = 0; i < channel_count; ++i)
            if (!effective[i] && desired[i] && !interlocked) {
                effective[i] = true;
                edge[i] = true; edge_source[i] = cause[i];
            }
#if ESU_SUPERVISED
        for (unsigned i = 0; i < channel_count; ++i)
            if (edge[i]) drive_changed[i] = now;
        // Feedback tracks the actual drive. Publish manual | drive, so a
        // same-line takeover does not manufacture a release and re-press.
        const uint8_t after = state_bits();
        takeover_edge = false;
        for (unsigned i = 0; i < channel_count; ++i) {
            edge[i] = ((before ^ after) & (1u << i)) != 0;
            if (!edge[i]) continue;
            edge_source[i] = sensed_changed[i] ? 0 : took_over ? 3 : 1;
            takeover_edge |= edge_source[i] == 3;
        }
#endif
        takeover_unchanged = took_over && !takeover_edge;
    }
    uint8_t state_bits() const {
        uint8_t result = 0;
        for (unsigned i = 0; i < channel_count; ++i) result |= unsigned(effective[i]) << i;
#if ESU_SUPERVISED
        result |= manual_bits();
#endif
        return result;
    }
};
}

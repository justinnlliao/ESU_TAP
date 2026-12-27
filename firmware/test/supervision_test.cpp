// Independent of ESP32, ROS and the relay model. Inject the auxiliary contacts.
#include "../shared/control.hpp"
#include <cassert>
#include <cstdint>

int main() {
    using namespace esu;
    static_assert(ESU_SUPERVISED == 1, "select v2_1 or v3_1");
    bool inputs[4] = {};
    Controller c;
    c.set_connected(true);
    c.sample(inputs, 0, false, 0);
    assert(!c.arm(true) && !c.request(0, true, 0));
    c.sample(inputs, 1, true, 0);
    c.sample(inputs, 50, true, 0);
    assert(!c.ready);
    c.sample(inputs, 51, true, 0);
    assert(c.ready && c.arm(true));

    uint32_t t = 60;
    for (unsigned i = 0; i < channel_count; ++i) {
        const uint8_t contact = 1u << i;
        assert(c.request(i, true, t));
        assert(!c.request((i + 1) % channel_count, true, t));
        c.sample(inputs, t, true, 0);
        assert(c.state_bits() == contact);
        c.sample(inputs, t + 10, true, contact);
        assert(c.request(i, false, t + 11));
        c.sample(inputs, t + 20, true, contact);
        assert(!c.state_bits());
        assert(!c.request((i + 1) % channel_count, true, t + 21));
        c.sample(inputs, t + 30, true, 0);
        t += 50;
    }
    assert(c.request(0, true, t));
    c.sample(inputs, t, true, 0);
    c.sample(inputs, t + 10, false, 1);
    assert(!c.ready && !c.armed && !c.state_bits());
    c.sample(inputs, t + 20, true, 0);
    c.sample(inputs, t + 80, true, 0);
    assert(!c.armed && !c.state_bits() && c.arm(true));
    assert(c.request(1, true, t + 81));
    c.sample(inputs, t + 90, true, 0);
    c.sample(inputs, t + 140, true, 0);
    assert(c.fault && !c.ready && !c.armed && !c.state_bits());
    c.sample(inputs, t + 200, true, 0);
    assert(!c.arm(true) && c.request(1, false, t + 200));

    Controller stuck;
    stuck.sample(inputs, 0, true, 0);
    stuck.sample(inputs, 51, true, 1);
    assert(stuck.fault && !stuck.ready);
    Controller both;
    both.sample(inputs, 0, true, 3);
    assert(both.fault);

    Controller local;
    local.sample(inputs, UINT32_MAX - 30, true, 0);
    local.sample(inputs, 21, true, 0);
    assert(local.ready);
    inputs[0] = inputs[1] = true;
    local.sample(inputs, 30, true, 0);
    local.sample(inputs, 80, true, 0);
    inputs[0] = false;
    local.sample(inputs, 90, true, 0);
    local.sample(inputs, 130, true, 0);
    assert(local.state_bits() == (pedal_connected ? 2 : 0) && !local.ready);
    inputs[1] = false;
    local.sample(inputs, 140, true, 0);
    local.sample(inputs, 180, true, 0);
    local.sample(inputs, 240, true, 0);
    assert(!local.ready); // Stuck-high permit must not resurrect control.
    for (unsigned drive = 0; drive < channel_count; ++drive) {
        for (unsigned pedal = 0; pedal < channel_count; ++pedal) {
            Controller h;
            h.set_connected(true);
            h.sample(inputs, 0, true, 0);
            h.sample(inputs, 60, true, 0);
            assert(h.arm(true) && h.request(drive, true, 61));
            h.sample(inputs, 70, true, 0);
            inputs[pedal] = true;
            h.sample(inputs, 80, false, 1u << drive);
            assert(h.took_over && !h.armed && !h.ready);
            for (unsigned i = 0; i < channel_count; ++i)
                assert(!h.effective[i] && !h.command[i]);
            if (pedal_connected && drive == pedal)
                assert(h.takeover_unchanged && !h.edge[pedal]);
            h.sample(inputs, 150, false, 0);
            assert(!h.fault && h.state_bits() == (pedal_connected ? 1u << pedal : 0u));
            h.sample(inputs, 160, false, 0, false);
            assert(!h.sense_valid && !h.state_bits() && !h.arm(true));
            h.sample(inputs, 200, false, 0);
            assert(!h.arm(true) && !h.effective[pedal]);
            inputs[pedal] = false;
            h.sample(inputs, 210, false, 0);
            h.sample(inputs, 250, false, 0);
            assert(!h.arm(true) && !h.state_bits());
            h.sample(inputs, 270, true, 0);
            h.sample(inputs, 330, true, 0);
            assert(h.ready && !h.armed && !h.state_bits() && !h.fault);
        }
    }
}

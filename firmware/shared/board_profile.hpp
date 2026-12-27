#pragma once
#include <stdint.h>

#ifndef ESU_BOARD_VERSION
#error Select an explicit PlatformIO environment for the PCB revision.
#endif

#ifndef ESU_SUPERVISED
#define ESU_SUPERVISED 0
#endif
#if ESU_SUPERVISED && ESU_BOARD_VERSION == 1
#error No supervised v1 profile exists.
#endif

namespace esu {
#if ESU_SUPERVISED
constexpr int run_pin = 32, permit_pin = 39, power_bad_pin = 5;
constexpr int feedback_pins[] = {36, 13, 16, 4};
// Initial bench settings. Measure contact travel, bounce and reset on the fixture.
constexpr uint32_t settle_ms = 50, feedback_ms = 50;
#endif
struct ChannelPins { uint8_t sense, relay, led; };
#if ESU_BOARD_VERSION == 1
constexpr unsigned channel_count = 2;
constexpr int watchdog_pin = -1;
constexpr ChannelPins pins[] = {{34, 26, 18}, {35, 27, 21}};
#elif ESU_BOARD_VERSION == 2
constexpr unsigned channel_count = 3;
constexpr int watchdog_pin = 14;
constexpr ChannelPins pins[] = {{35, 26, 23}, {34, 27, 22}, {17, 19, 21}};
#elif ESU_BOARD_VERSION == 3
constexpr unsigned channel_count = 4;
constexpr int watchdog_pin = 14;
constexpr ChannelPins pins[] = {{35, 26, 23}, {34, 27, 22}, {17, 19, 21}, {25, 33, 18}};
#else
#error Unknown board profile; never infer pin mapping from the ESP32 model.
#endif
// PEDAL_CONNECTED (default 1): a foot pedal is wired to the sense inputs.
// Build with -DESU_PEDAL_CONNECTED=0 (software/esu.py --no-pedal) for
// standalone/autonomous use. Original boards ignore their sense pins so unwired
// inputs cannot read as phantom presses. On .1 boards this selects telemetry
// only. The wired pedal and its hardware inhibit are present in either build.
#ifndef ESU_PEDAL_CONNECTED
#define ESU_PEDAL_CONNECTED 1
#endif
constexpr bool pedal_connected = ESU_PEDAL_CONNECTED != 0;
// Serial baud, every profile. The PC side checks the same value
// (pedal_controller/protocol.py BAUD, software/esu.py BAUD); a test keeps
// all three equal.
constexpr uint32_t baud = 115200;
constexpr uint32_t lease_ms = 500; // Prototype bench setting, NOT a validated safety limit.
constexpr uint32_t refresh_ms = 100;
constexpr uint32_t debounce_ms = 30;
// Break-before-make: after any output opens, no output closes for this long.
// Shorter than the 10 ms control cycle, so a delayed close happens on the next
// cycle; longer than the relays' few-ms release time (check the datasheet).
constexpr uint32_t interlock_ms = 5;
constexpr const char* services[] = {"/esu/cut", "/esu/coag", "/esu/bipolar", "/esu/ligasure"};
}

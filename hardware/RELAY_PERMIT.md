# Relay power on v2.1 and v3.1

[v2.1](esu-tap-v2.1/README.md) and [v3.1](esu-tap-v3.1/README.md)
are routed KiCad 10 design candidates for review on a **generator-disconnected,
low-voltage fixture**. Neither version has been built or qualified. The
[original fault review](../docs/contributors/HARDWARE_FAULT_HANDLING.md) and
[v2 test record](../docs/SAFETY.md) describe the parent boards.

## Intended behavior

F1 feeds the reverse-polarity MOSFET Q11. Q12 switches the resulting
`RAW_5V` to `+5V` for the relay coils, their flyback cathodes and the
blue indicator. D1, C2 and C3 remain upstream of Q12. USB powers the
logic through the DevKit. The firmware pin assignments are shared with
the parent boards.

1. U11 monitors undervoltage at about 4.26 V nominal and receives the
   existing watchdog output `WD_OK`. U14 monitors overvoltage at about
   5.48 V nominal. Either device can pull `HEALTH` low.
2. Low `HEALTH` clears U12A. Its Q output then holds U12B clear. R36 pulls
   Q13 off when the latch output is undriven. R37 pulls Q12’s gate up to
   its source in the off state. Q1 retains its direct watchdog connection.
3. Once supervision recovers, a rising GPIO14 heartbeat sets U12A.
   A subsequent rising edge from SW1 clocks U12B. U13 checks that all
   activation commands are low. J8 carries that signal back to the latch
   only when the fixture independently confirms every pedal is released.
   With J8 open, R41 holds the latch data low.
4. U12B drives `PERMIT`. A supervision fault drops the switched supply
   through Q12. D21 provides a return path for coil current if a
   low-side driver stays on during the shutdown. Measure the rail
   excursion and relay release time together.
5. U15 opens the pedal sense paths when permit is low and when USB
   logic power is absent. The connector-side protection diodes remain
   referenced to board ground. Measure bypass leakage and verify the
   external line voltage stays within the switching and protection limits.

**Connect J8 to an independent, voltage-free fixture contact configured
to close only when all pedals are released.** Pin 1 sends the controller
idle signal. Pin 2 returns it to the latch. Keep the header open if the
fixture lacks that signal. A jumper across J8 defeats the physical pedal
check. The contact is sampled at ARM so a subsequent pedal press can be
forwarded normally. Stop command renewal and clear requests before
arming. The blue LED indicates switched rail voltage. Software arming is
a separate step.

## Boundaries

- Manual fallback can pass a held pedal. Contact transfer can interrupt
  continuity. The observed v2 reconnect dropout has no measured resolution yet.
- The idle check samples command lines and the J8 fixture contact at ARM.
  A contact stuck closed can defeat the pedal check. Arming with a failed
  driver can energize its relay. A welded relay or a failed-short Q12 can
  defeat inhibition. A held pedal can continue through manual bypass.
- A heartbeat edge does not prove application health. A short MCU reset,
  USB serial reconnect or supply dip that never trips supervision can leave
  the permit set. No hardware feedback goes to ROS. Its reported state
  can disagree with the contacts. The unchanged firmware still allows
  simultaneous channels. Runtime exclusion remains a separate decision.
- Use a regulated, current-limited 5 V source. Q11 and Q12 are rated for
  higher voltages than D1’s specified pulse clamp. D1 and F1 still
  require validation with the actual supply, cable and surge conditions.
  Evaluate reset timing, hold-up energy and transfer on a disconnected fixture.

## Additional parts per board

| Refs | Selection | Package / purpose |
| --- | --- | --- |
| U11 | [TPS3808G01DBVR](https://www.ti.com/lit/ds/symlink/tps3808.pdf) | SOT-23-6, CT open |
| U12 | [SN74HCS74DR](https://www.ti.com/lit/ds/symlink/sn74hcs74.pdf) | SOIC-14, Schmitt inputs |
| U13 | [CD74HC4002M](https://www.ti.com/lit/ds/symlink/cd74hc4002.pdf) | SOIC-14, four-input NOR |
| U14 | [TPS3700DDCR](https://www.ti.com/lit/ds/symlink/tps3700.pdf) | SOT-23-6 overvoltage detector |
| U15 | [ADG4612BRUZ](https://www.analog.com/en/products/adg4612.html) | TSSOP-16 switch with power-off protection |
| Q11, Q12 | [AO3407A](https://www.aosmd.com/products/mosfets/p-channel-mosfets-8v-60v/ao3407a) | SOT-23 reverse polarity and relay supply |
| Q13 | AO3400A | SOT-23 gate pull-down |
| D21 | SS14 | SMA Schottky clamp |
| J8 | 2.54 mm two-pin SMD header | Independent pedal-release contact |
| SW1 | PTS810 series | Front, normally open momentary. Confirm actuator height and pad pairing |
| R31, R32 | 95.3 kΩ, 10 kΩ respectively, 1% | 0603 undervoltage divider |
| R38, R39 | 127 kΩ, 10 kΩ respectively, 1% | 0603 overvoltage divider |
| R33, R35–R37, R41 | 10 kΩ | 0603 |
| R34, R40 | 1 kΩ | 0603 |
| C11, C13, C14, C17, C18 | 100 nF | 0603 ceramic bypass |
| C12, C15, C16 | 1 µF | 0603 ceramic, verify effective capacitance under bias |

The [5 V G6K data](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6k.pdf)
give 21.1 mA nominal per coil. Six or eight coils give 126.6 or 168.8 mA
before the LED and tolerances. Check the coil voltage with the supply
at its minimum and all coils on. For comparison, two AO3407A devices
at 71 mΩ each drop about 24 mV at 169 mA at the datasheet test
temperature and gate drive. The cable and PTC have additional drops.
Check the rear component clearance to the enclosure.
Confirm orderable parts and assembly rotations before generating a fresh
two-sided BOM, placement file and fabrication set. No release exports are included.

## Reproduce the design checks

From the repository root with Python 3 and KiCad 10 on PATH, run
`python hardware/check_relay_permit.py`. Use `--cli` to supply the full
path to kicad-cli if necessary. The check exports temporary netlists,
compares each existing pin with its parent, checks supply and latch
connections, refills zones in memory and runs ERC, DRC and schematic parity.

The pin audit includes the split sense nets, relay rail, fault outputs
and J8 path. The KiCad 10.0.2 checks passed with four inherited
symbol-library warnings and nine inherited footprint-library warnings
per board.

## Fixture acceptance record to collect

Define limits for response, contact interruption, minimum rail voltage and
release time with the lab reviewer before testing. Record the board serial,
firmware revision, loads, scope traces and actual contact continuity.

| Exercise | Evidence to capture |
| --- | --- |
| USB only, barrel only, both startup orders, ARM held | No unintended coil pickup. Check the manual signal and common paths |
| Missing heartbeat or any command high at ARM | Permit remains low. Repeat for every channel |
| Pedal held, then ARM with J8 open | Permit stays low. Confirm continuity in bypass |
| Valid heartbeat, no commands, J8 closed, fresh press | Rail rises and bypass transfers. Measure switch bounce and contact timing |
| Positive or reverse barrel fault with current limits | Measure Q12 input, gate and output. Verify fault latches and a fresh press is required |
| Freeze heartbeat at both levels with a drive high | Capture WD_OK, HEALTH, PERMIT, rail and contacts through multiple watchdog periods |
| Restore heartbeat or cycle either supply | No automatic pickup after a detected fault. Require a fresh press |
| USB reconnect, MCU reset, slow ramps and short dips | Identify cases where supervision never asserts. Measure any held-pedal gap |
| Simulated driver short and welded contacts on dummy loads | Measure negative rail excursion and current in D21. Record any failure to interrupt at the contacts |

Use the [watchdog timing specification](https://www.ti.com/lit/ds/symlink/tps3823.pdf)
and measured switching delays when interpreting results. CAD checks cannot
establish these behaviors.

# Relay power on v2.1 and v3.1

[v2.1](esu-tap-v2.1/README.md) and [v3.1](esu-tap-v3.1/README.md)
are routed KiCad 10 design candidates for review on a **generator-disconnected,
low-voltage fixture**. Neither version has been built or qualified. The
[original fault review](../docs/contributors/HARDWARE_FAULT_HANDLING.md) and
[v2 test record](../docs/SAFETY.md) describe the parent boards.

## Intended behavior

The protected barrel supply is now `RAW_5V`. U14 switches it to `+5V`,
which feeds all activation and bypass coils, their flyback cathodes and
the blue indicator. C2, C3 and the TVS remain upstream. USB supplies the
logic through the DevKit. No new ESP32 pins are used.

1. U11 monitors the protected input. The nominal falling threshold is
   0.405 V × (1 + 93.1 / 10) ≈ 4.18 V. Its manual reset input also receives
   the existing watchdog output `WD_OK`. Either fault pulls `HEALTH` low.
2. Low `HEALTH` clears U12A. Its Q output then holds U12B clear. R36 pulls
   switch enable down when the latch output is undriven. Q1 retains its
   direct watchdog connection for bypass release.
3. Once supervision recovers, a rising GPIO14 heartbeat sets U12A.
   A subsequent rising edge from SW1 clocks U12B. U13 drives its data input
   high only when all activation commands are low. A held button should
   require release and another press after recovery.
4. U12B drives `PERMIT`. If the watchdog asserts again, the intended result
   is removal of coil power even with a high command or a stuck low-side
   driver. Resuming the heartbeat alone should leave the rail off. U14's
   discharge pin is tied to its output. Measure the actual release delay.

**Before pressing ARM**, release every pedal, stop command renewal, clear
all requests and verify the controller is idle. Check that the blue LED is
off before the press. It indicates switched voltage only. The physical
button is separate from software arming. Pressing it during an active drive
can drop the permit and transfer control to the pedals.

## Boundaries

- Manual fallback can pass a held pedal. Contact transfer can interrupt
  continuity. The observed v2 reconnect dropout has no measured resolution yet.
- The idle check samples command lines only at ARM. It cannot detect a
  shorted transistor, a welded contact or an impending command. Arming
  with a failed driver can energize its relay. A failed-closed U14 can
  defeat inhibition. There is no independent all-energy stop.
- A heartbeat edge does not prove application health. A short MCU reset,
  USB serial reconnect or supply dip that never trips supervision can leave
  the permit set. No hardware feedback goes to ROS. Its reported state
  can disagree with the contacts. The unchanged firmware still allows
  simultaneous channels. Runtime exclusion remains a separate decision.
- Review reset and supply sequencing, latch timing, noise on the ARM input,
  logic brownout, backfeed, surge limits and switch failure modes before
  authorizing a build. The input TVS alone does not guarantee U14 stays
  within its ratings. An independent qualified review is required before
  drawing safety conclusions.

## Additional parts per board

| Refs | Selection | Package / purpose |
| --- | --- | --- |
| U11 | [TPS3808G01DBVR](https://www.ti.com/lit/ds/symlink/tps3808.pdf) | SOT-23-6, CT open |
| U12 | [SN74HCS74DR](https://www.ti.com/lit/ds/symlink/sn74hcs74.pdf) | SOIC-14, Schmitt inputs |
| U13 | [CD74HC4002M](https://www.ti.com/lit/ds/symlink/cd74hc4002.pdf) | SOIC-14, four-input NOR |
| U14 | [TPS22919DCKR](https://www.ti.com/lit/ds/symlink/tps22919.pdf) | SC-70-6, active-high load switch |
| SW1 | PTS810 series | Front, normally open momentary. Confirm actuator height and pad pairing |
| R31, R32 | 93.1 kΩ, 10 kΩ respectively, 1% | 0603 voltage divider |
| R33, R35, R36 | 10 kΩ | 0603 |
| R34 | 1 kΩ | 0603 |
| C11, C13, C14 | 100 nF | 0603 ceramic bypass |
| C12, C15, C16 | 1 µF | 0603 ceramic, verify effective capacitance under bias |

The [5 V G6K data](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6k.pdf)
give 21.1 mA nominal per coil. Six or eight coils give 126.6 or 168.8 mA
before the LED and tolerances. Verify pickup margin after the PTC, Schottky
and switch drops. Check the rear component clearance to the enclosure.
Confirm orderable parts and assembly rotations before generating a fresh
two-sided BOM, placement file and fabrication set. No release exports are included.

## Reproduce the design checks

From the repository root with Python 3 and KiCad 10 on PATH, run
`python hardware/check_relay_permit.py`. Use `--cli` to supply the full
path to kicad-cli if necessary. The check exports temporary netlists,
compares each existing pin with its parent, checks supply and latch
connections, refills zones in memory and runs ERC, DRC and schematic parity.

Both projects passed with KiCad 10.0.2. Each retained four symbol-library
differences, the CONN/SNS_EXT naming warning and nine footprint-library
differences. No new rule exclusions were added.

## Fixture acceptance record to collect

Define limits for response, contact interruption, minimum rail voltage and
release time with the lab reviewer before testing. Record the board serial,
firmware revision, loads, scope traces and actual contact continuity.

| Exercise | Evidence to capture |
| --- | --- |
| USB only, barrel only, both startup orders, ARM held | No unintended coil pickup. Check the manual signal and common paths |
| Missing heartbeat or any command high at ARM | Permit remains low. Repeat for every channel |
| Valid heartbeat, no commands, fresh press | Rail rises and bypass transfers. Measure switch bounce and contact timing |
| Freeze heartbeat at both levels with a drive high | Capture WD_OK, HEALTH, PERMIT, rail and contacts through multiple watchdog periods |
| Restore heartbeat or cycle either supply | No automatic pickup after a detected fault. Require a fresh press |
| USB reconnect, MCU reset, slow ramps and short dips | Identify cases where supervision never asserts. Measure any held-pedal gap |
| Simulated driver short and welded contacts on dummy loads | Distinguish loss of coil voltage from actual contact opening. Record failure to interrupt |

Use the [watchdog timing specification](https://www.ti.com/lit/ds/symlink/tps3823.pdf)
and measured switching delays when interpreting results. CAD checks cannot
establish these behaviors.

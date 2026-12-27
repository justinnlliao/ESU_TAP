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
logic through the DevKit. The original channel pins and GPIO14 remain in use.
Select the matching **v2.1** or **v3.1** firmware profile.

1. U11 monitors undervoltage at about 4.26 V nominal and receives the
   watchdog output `WD_OK`. GPIO32 releases the active-low watchdog
   reset input while the control task runs. R42 pulls it low when GPIO32
   is high impedance. C19 bypasses the watchdog supply. U14 monitors overvoltage at about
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
5. Each pedal signal now goes to a bypass relay's common terminal.
   The NC throw goes to the generator terminal. Only the NO throw feeds
   that channel's protection diode and U15 through `*_PICK`. The spare
   pole on the mono return relay also has to close to pass `PERMIT` to
   `TRANSFER_OK`. R43 holds it low otherwise. This gates U15 even if
   the relay supply is present. A released pedal with a signal contact
   still on NC has no direct path through U15 in the ideal contact model.
6. Each activation relay has an auxiliary NO pole to ground. External
   pull-ups make a closed contact read LOW. These contacts indicate
   relay motion. They cannot establish continuity of the other pole or
   confirm the state of any connected equipment.

**Connect J8 to an independent, voltage-free fixture contact configured
to close only when all pedals are released.** Pin 1 sends the controller
idle signal. Pin 2 returns it to the latch. Keep the header open if the
fixture lacks that signal. A jumper across J8 defeats the physical pedal
check. The contact is sampled at ARM so a subsequent pedal press can be
forwarded normally. Stop command renewal and clear requests before
arming. The blue LED indicates switched rail voltage. Software arming is
a separate step.

## Firmware and ROS

| Function | ESP32 GPIO | Connection |
| --- | --- | --- |
| MCU_RUN | 32 | Watchdog manual reset, R42 pull-down |
| TRANSFER_OK | 39 | Switched permit, R43 pull-down |
| CUT_FB, COAG_FB | 36, 13 | R44, R45 pull-ups |
| BI_FB | 16 | R46 pull-up |
| LIGA_FB | 4 | R47 pull-up on v3.1 only |

Use the ESP32-DevKitC-32E specified in the design. GPIO36 and GPIO39
are input-only. Build with `python3 software/esu.py build --board v2.1`
or `--board v3.1`. The same revision names apply to the host commands.
Keep the generator disconnected for all checks.

After transfer, require 50 ms of released inputs and open activation
contacts. A transfer loss clears all drive requests and software arming.
A competing ON request is rejected. Simultaneous pedal inputs inhibit drive
until release. Switching waits for the previous auxiliary contact to open.
A contact mismatch still present 50 ms after a drive change, or multiple
closed auxiliary contacts, latches a fault and pulls MCU_RUN low. Inspect
the fixture before resetting the controller. Both 50 ms settings are
provisional bench values. Standalone builds still require the J8 fixture
and ignore pedal sense inputs.

Protocol 2 retains the drive bitmap in `/esu/activation_state`. The
`/esu/capabilities` snapshot also reports `hardware_ready`, `feedback_fault`
and `contacts` (closed auxiliary contacts, in CUT, COAG, bipolar, LigaSure
bit order starting at bit 0). The software mock assumes ideal contacts.

## Boundaries

- Manual fallback can pass a held pedal. Contact transfer can interrupt
  continuity. The observed v2 reconnect dropout has no measured resolution yet.
- The idle check samples command lines and the J8 fixture contact at ARM.
  A contact stuck closed can defeat the pedal check. Arming with a failed
  driver can energize its relay. A welded relay or a failed-short Q12 can
  defeat inhibition. A held pedal can continue through manual bypass.
- The mono signal and return use separate relays. If a pedal is held as
  the return transfers before the signal, a generator signal terminal can
  still reach board ground through the closed pedal. J8 is sampled only
  at ARM. Measure pickup, drop-out and bounce on dummy loads. The spare
  pole observes only the mono return relay. No galvanic isolation or
  force-guided contact behavior is assumed.
- A heartbeat cannot prove the application is healthy. Verify that reset
  actually releases GPIO32 and that supervision sees the pulse. A serial
  disconnect alone need not reset the chip. Fault timing and behavior
  during a supply transient require measurements.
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
| J8 | [Samtec TSM-102-01-L-SV-P-TR](https://suddendocs.samtec.com/prints/tsm-1xx-xx-xx-sv-xx-xxx-xx-footprint.pdf) | 2.54 mm header, alternating tails, no alignment posts |
| SW1 | [PTS810SJM250SMTRLFS](https://www.lcsc.com/product-detail/C116501.html) | Front, normally open momentary. Confirm actuator height and pad pairing |
| R31, R32 | 95.3 kΩ, 10 kΩ respectively, 1% | 0603 undervoltage divider |
| R38, R39 | 127 kΩ, 10 kΩ respectively, 1% | 0603 overvoltage divider |
| R33, R35–R37, R41, R43–R46, R47 (v3.1 only) | 10 kΩ | 0603 |
| R34, R40, R42 | 1 kΩ | 0603 |
| C11, C13, C14, C17–C19 | 100 nF | 0603 ceramic bypass |
| C12, C15, C16 | 1 µF | 0603 ceramic, verify effective capacitance under bias |

The [5 V G6K data](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6k.pdf)
give 21.1 mA nominal per coil. Six or eight coils give 126.6 or 168.8 mA
before the LED and tolerances. Check the coil voltage with the supply
at its minimum and all coils on. For comparison, two AO3407A devices
at [78 mΩ maximum each](https://www.aosmd.com/sites/default/files/res/datasheets/AO3407A.pdf)
drop about 26 mV at 169 mA at the specified test temperature and −4.5 V
gate drive. The cable and PTC have additional drops.
Check the rear component clearance to the enclosure.
Confirm orderable parts and assembly rotations before generating a fresh
two-sided BOM, placement file and fabrication set. No release exports are included.

## Reproduce the design checks

From the repository root with Python 3 and KiCad 10 on PATH, run
`python hardware/check_relay_permit.py`. Use `--cli` to supply the full
path to kicad-cli if necessary. The check exports temporary netlists,
compares each existing pin with its parent, checks supply and latch
connections, refills zones in memory and runs ERC, DRC and schematic parity.

The check also compares 0.30 mm via drills with both mask and paste
layers using a 0.10 mm review margin, verifies SMD supplier fields, and
tests the ideal contact model for all settled pedal and command
combinations. It exercises independent relay positions with released
pedals. It cannot simulate contact skew within a relay, loaded voltage,
assembly orientation, or switch bounce.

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
| Block one bypass relay on the fixture | Check its PICK node and both sides of U15. Record TRANSFER_OK separately |
| Hold one auxiliary input high or low, then request two channels | Confirm inhibition, fault indication and re-arm behavior |
| USB reconnect, MCU reset, slow ramps and short dips | Identify cases where supervision never asserts. Measure any held-pedal gap |
| Simulated driver short and welded contacts on dummy loads | Measure negative rail excursion and current in D21. Record any failure to interrupt at the contacts |

Use the [watchdog timing specification](https://www.ti.com/lit/ds/symlink/tps3823.pdf)
and measured switching delays when interpreting results. CAD checks cannot
establish these behaviors.

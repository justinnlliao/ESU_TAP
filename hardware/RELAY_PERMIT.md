# Direct pedal paths on v2.1 and v3.1

**For disconnected, low-voltage bench tests only.** Keep the generator
disconnected. Neither board has been built or qualified. Use a passive
high-impedance measuring fixture with no external excitation. These designs
put voltage on the terminals when the barrel supply is present. They do
not provide a transparent, voltage-free interface to other equipment.

## What changed and why

| Design | Manual path | Computer path | Consequence |
| --- | --- | --- | --- |
| Original v2 and v3 | Relays select bypass or powered sensing. Firmware reproduces a press when powered. | The watchdog controls the bypass relays. | Reset can break a held contact during transfer. A frozen activation driver can stay energized. |
| Earlier .1 candidate through [6ef6f0c](https://github.com/justinnlliao/ESU_TAP/commit/6ef6f0c3d7fba90bfbe8dccd47be2398d21f9074) | Transfer relays and U15 disconnect the sense inputs during bypass. J8 samples an independent all-released contact at ARM. | Supply supervision, heartbeat, manual ARM, switched coil power and auxiliary feedback. | A stock single-contact pedal cannot provide the J8 signal. Separate contacts can switch at different times. |
| Current [v2.1](esu-tap-v2.1/README.md) and [v3.1](esu-tap-v3.1/README.md) | Each pedal and return goes directly to its matching fixture terminal. Floating monitors observe the contacts. | One normally open relay and a 100 Ω resistor per channel. A detected press clears the hardware permit. | A reset cannot switch the pedal wiring. Takeover can be detected even on the commanded channel within the bench limits below. |

The parent [fault review](../docs/contributors/HARDWARE_FAULT_HANDLING.md)
and [test record](../docs/SAFETY.md) remain historical evidence. The changes
remove the relay-transfer mechanism for the reported dropout. Actual
continuity and waveform quality still require measurement.

## Existing harness

The connector locations and pad order are retained. No J8, jumper, new
pedal conductors or separate release switch are used. The SIM markings
identify the passive fixture side. Schematic GEN net names are retained.
Confirm the actual switches are normally open, voltage-free contacts
and check continuity against these pad numbers with the pedals disconnected.

| Pedal → fixture | Signals on both connectors | Common on both connectors |
| --- | --- | --- |
| J1 → J3 | 2 CUT, 3 COAG | 1 and 4 MONO |
| J2 → J4 | 2 bipolar | 1 and 3 BI |
| J6 → J7 on v3.1 | 2 LigaSure | 1 and 3 LIGA |

Keep the three common domains separate from each other and from USB and
logic ground. Use floating measurement inputs. A grounded scope lead can
join domains. A disconnected pedal looks released. There is no cable
continuity diagnostic.

## Held pedal and manual fallback

| Event | Manual contacts | Computer branch |
| --- | --- | --- |
| No power, USB only, reset or watchdog fault | Copper remains continuous. A held pedal stays closed. | No new permit until supervision recovers and SW1 is pressed. |
| Power returns with a pedal held | The contact remains closed. | The detector holds the permit latch clear. Releasing the pedal alone cannot set it. |
| Pedal pressed during a command | Contact closes immediately, including on the same channel. | Detection clears the latch and software requests. Relay opening takes time. |
| Two pedals pressed | Both physical paths close. | Inhibited. Firmware cannot interlock direct copper. |
| ROS connection lost | Direct path remains available. | Firmware disarms on detected loss or lease expiry. USB data loss alone need not trip hardware. |

**Manual fallback preserves a held press.** An automatic release on fault
would require interrupting that same path. A different-channel takeover
can overlap the outgoing relay until it opens. A machine requiring
mutually exclusive closures or release-before-resume cannot rely on this
design. Welds, a failed driver, a failed-short supply switch or a failed
detector can defeat computer inhibition. This is not an emergency stop.

## Electrical model and limits

Each family uses its own [ADuM5242](https://www.analog.com/media/en/technical-documentation/data-sheets/adum5240_5241_5242.pdf)
(U16–U18 as fitted) and a dual
[MCP6562](https://ww1.microchip.com/downloads/en/DeviceDoc/MCP6561-1R-1U-2-4-1.8V-Low-Power-Push-Pull-Output-Comparator-DS20002139E.pdf)
(U20–U22). The monitor supply comes from RAW_5V upstream of the computer
permit. The two mono channels share their floating reference. The old
logic-ground input clamps and transfer switches have been removed.
No isolation rating, patient protection, ESD immunity or EMC performance
has been established for the assembly.

- R54–R57, as fitted, bias each terminal from its local rail through 2.2 kΩ. A closed
  contact carries up to about 2.53 mA per channel at 5.5 V and −1% resistance.
  Check the pedal's permitted sensing current and minimum wetting load.
- R50–R53 are 100 Ω in series with the computer NO contacts only. A direct
  parallel short would hide a same-channel pedal press. The monitor reads
  through R58–R61 (10 kΩ). R66–R71 set the local threshold to 1/48 of the rail.
- At 5 V with a high-impedance load, expect about 5 V open, 217 mV commanded
  and at most about 12 mV for a single 5 Ω pedal loop. The nominal threshold
  is 104 mV. A physical press pulls the voltage below threshold even if the
  computer contact is still closed. U15 translates released-high monitor
  outputs to active-high pedal inputs. R62–R65 bias undriven inputs toward
  inhibition.
- The automated DC check assumes a 4.5–5.5 V floating rail, 1% resistors,
  a passive load of at least 1 MΩ, at most 5 Ω total closed-loop resistance
  and a **provisional** 25 mV error allowance. It also allows for a second
  mono channel sharing the return. The minimum modeled margin is about
  46 mV after that allowance. Measure comparator offset, noise, cable
  resistance, bounce, leakage and the actual return drop before relying on it.
  Static arithmetic cannot establish transient behavior.
- The dummy receiver must distinguish the commanded level from an open
  line. A 100 Ω closure or the applied bias may be incompatible with a
  generator. Its open voltage, polarity, current, maximum accepted closure
  resistance and permitted external excitation are unknown. Do not connect
  these boards to a generator or extrapolate bench results to clinical use.

## Power, inhibit and feedback

F1 and Q11 protect the barrel input. Use a regulated, current-limited 5 V
bench supply. USB powers the DevKit. D1, C2 and C3 and monitor power
remain upstream of Q12. The revised R31/R32 and R38/R39 pairs give
approximately 4.66 V and 5.20 V nominal supervision thresholds. Account for
divider and detector tolerances, cable, fuse and MOSFET drops. The
isolator data sheet lists 140 mA maximum input at full external load per
device. Budget for two or three devices plus three or four
[5 V G6K coils](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6k.pdf)
at 21.1 mA nominal each, indicators and startup transients. Verify thermal
rise, filtered ripple and startup under load. The supply switches and PTC
have not been qualified for fault conditions.

1. GPIO32 releases watchdog reset. R42 pulls it low when undriven.
   U11 combines undervoltage with WD_OK. U14 checks overvoltage. HEALTH
   clears U12A on a fault. A fresh GPIO14 edge sets its output.
2. U13B detects any HIGH pedal input. U15 inverts ALL_CLEAR and Q14
   pulls CLEAR_N low, asynchronously clearing U12B through the R43 network.
   With no pedal pressed, R43 passes the U12A heartbeat qualification.
   U13A and R40/R41 require all drive requests low at the SW1 edge.
3. U12B drives PERMIT, Q13 and Q12. D21 provides a coil-current return on
   shutdown. The blue indicator shows switched voltage. SW1 enables only
   the computer branch. A new software arm is also required after takeover.
4. U2–U4 and U5 where fitted use their second NO pole for active-low feedback.
   This detects auxiliary contact motion. It cannot prove closure or opening
   of the output pole. No force-guided behavior is assumed.

The .1 projects carry local G6K footprints. The pad rows are 7.00 mm
apart with 0.80 × 1.80 mm lands per the [Omron G6K-2F-Y top view, page 6](https://components.omron.com/eu-en/datasheet_pdf/K106-E1.pdf#page=6).
Pin 1 is coil positive and pin 8 is the low side. The output NO pair is
3–4 and the feedback NO pair is 6–5. The checker measures row spacing,
pitch and pad dimensions in the exported front paste artwork.

## Firmware and ROS

Use the current matching .1 build and host software together. The earlier
J8 image and hardware are incompatible with this revision even though the
project names are retained. Run `python3 software/esu.py build --board v2.1`
or select `v3.1`. The supervised firmware identifier is `3.3.0-bench`.

| Function | ESP32 GPIO |
| --- | --- |
| CUT sense / drive / LED / auxiliary | 35 / 26 / 23 / 36 |
| COAG sense / drive / LED / auxiliary | 34 / 27 / 22 / 13 |
| Bipolar sense / drive / LED / auxiliary | 17 / 19 / 21 / 16 |
| LigaSure on v3.1 | 25 / 33 / 18 / 4 |
| Watchdog heartbeat / MCU_RUN | 14 / 32 |
| PERMIT / PWR_BAD | 39 / 5 |

GPIO5 is a [strapping pin](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32/schematic-checklist.html).
PWR_BAD is intended to be high during reset while MCU_RUN is low.
Verify strap levels and boot with both supply sequences. GPIO34–39 are
used only as inputs. U15 is a [3.3 V Schmitt inverter with 5 V tolerant inputs](https://www.ti.com/product/SN74LVC14A).

A raw press drops computer requests on the first sample. Release is
debounced for 30 ms. A permit and 50 ms of quiet inputs and open
feedback qualify software arming. A stale high permit following a press
requires an observed low before requalification. A contact mismatch for
50 ms or multiple closed auxiliary contacts latches a fault and pulls
MCU_RUN low. These are provisional bench timings. Standalone builds omit
pedal telemetry. Physical continuity and inhibition still apply.

Protocol 2 keeps the existing bit positions. The LEDs and
`/esu/activation_state` report the union of sensed manual presses and
computer drive requests. A same-channel takeover keeps the bit set and
reports source 3. `/esu/capabilities` adds `manual` and `sense_valid` to
`hardware_ready`, `feedback_fault` and `contacts`. Validity reflects
supervision only. It cannot diagnose a single failed sensor. With invalid
sensing, zero reported pedal bits mean **unknown**, even if a pedal is
physically held. The mock assumes ideal contacts and a fresh hardware
arm after release. None of these values is measured generator state.

## Verification before any bench decision

Run `python hardware/check_relay_permit.py` with Python 3 and KiCad 10 on
PATH, or supply `--cli`. It checks ERC, DRC, parity, via drills against
mask/paste, SMD supplier fields, exported pin maps, direct terminal pairs
and DC margins. The host tests cover injected feedback, command expiry,
takeover, permit drop and reset. The KiCad BOM covers SMD assembly. Source the terminal blocks, barrel jack,
DevKit and mounting hardware separately. No production exports are supplied.

On a passive fixture, record board and firmware identifiers, instrument
loading, scope traces and measured limits for each channel.

- With power removed, check the entire harness and each matching signal
  and return. Confirm separation between domains and from USB ground.
- Hold each pedal across power ramps, USB reconnect, MCU reset, watchdog
  timeout and recovery. Check continuous closure independently of telemetry.
  Hold SW1 during recovery and confirm it cannot cause automatic pickup.
- Measure local rails, reference, open, command-only and held voltages,
  including same-line takeover and both mono pedals. Test sensor power
  loss and stuck inputs. Stop if the assumed margins do not hold.
- Capture PERMIT, supply, auxiliary and actual contact timing during every
  cross-channel takeover. Measure overlap, bounce, rail excursion and
  release on both watchdog polarities. Test low/high supply faults,
  reversal with current limits, shorted drivers and simulated welded
  contacts under the lab's approved fixture procedure.
- Inspect two-sided assembly, pin-one orientation, enclosure clearance
  and fresh supplier data. Keep the fixture disconnected from all
  generators. Resolve any unexpected activation or missed press first.

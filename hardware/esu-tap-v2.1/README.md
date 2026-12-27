# ESU-TAP v2.1

**Unbuilt candidate for a passive bench fixture. Keep the generator
disconnected.** Open the [KiCad 10 project](esu_tap_v2_1.kicad_pro)
in this checkout. Read the [wiring, electrical limits and test plan](../RELAY_PERMIT.md)
before connecting any pedals or instrumentation.

The three channels cover CUT, COAG, bipolar.
The original terminal positions and pin order are retained. Each
normally open pedal and its return pass straight through. The separate
computer branch has a 100 Ω series resistor. The powered detector applies
a floating bias to the terminals. No extra pedal contact or wiring is
required. A held pedal remains closed through a reset or power loss.

Use the current `v2_1` firmware and host code from the same commit.
Run `python3 software/esu.py build --board v2.1` for a bench build.
Older images for the earlier .1 transfer circuit are incompatible.
SW1 enables computer control after release. A physical press clears
the permit. The blue indicator shows switched coil power.

The design uses both PCB sides. Generate new review exports from this
revision. Parent-board fabrication files are incompatible.

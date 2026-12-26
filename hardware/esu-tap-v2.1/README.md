# ESU-TAP v2.1

**Unbuilt bench candidate.** Open [the KiCad 10 project](esu_tap_v2_1.kicad_pro)
in this checkout. It shares the [v2 libraries](../esu-tap-v2/libraries).
The six relays serve CUT, COAG and bipolar. Connector locations, the ESP32
pin map and the board outline follow v2. Use the v2 firmware profile.

Read the [relay power design, new parts and fixture checks](../RELAY_PERMIT.md).
The front ARM button and rear components require two-sided assembly.
U9 monitors the heartbeat. Q11 and Q12 control the coil supply. D7 clamps
the bypass coils. The blue D6 monitors the switched rail through R14.
ARM requires the fixture's independent pedal-release contact on J8.

Keep the generator disconnected. The earlier v2 bench results and production
exports apply only to the original design.

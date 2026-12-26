# ESU-TAP v3.1

**Unbuilt bench candidate.** Open [the KiCad 10 project](esu_tap_v3_1.kicad_pro)
in this checkout. It shares the [v3 libraries](../esu-tap-v3/libraries).
The eight relays serve CUT, COAG, bipolar and LigaSure. Connector locations,
the ESP32 pin map and the board outline follow v3. Use the v3 firmware profile.

Read the [relay power design, new parts and fixture checks](../RELAY_PERMIT.md).
The front ARM button and rear components require two-sided assembly.
U10 monitors the heartbeat. Q11 and Q12 control the coil supply. D8 clamps
the bypass coils. The blue D7 monitors the switched rail through R18.
ARM requires the fixture's independent pedal-release contact on J8.

Keep the generator disconnected. Do not use v3 manufacturing exports for v3.1.

# ESU-TAP v2.1

**Unbuilt bench candidate.** Open [the KiCad 10 project](esu_tap_v2_1.kicad_pro)
in this checkout. It shares the [v2 libraries](../esu-tap-v2/libraries).
The six relays serve CUT, COAG and bipolar. The outline, terminal
locations, channel GPIOs and watchdog heartbeat match v2. Use the **v2.1**
firmware profile for the new run, transfer and contact feedback lines.

Build from the repository root on the supported host with
`python3 software/esu.py build --board v2.1`. The PlatformIO environment
is `v2_1`. An older image leaves MCU_RUN undriven and the board inhibited.

Read the [relay power design, new parts and fixture checks](../RELAY_PERMIT.md).
The front ARM button and rear components require two-sided assembly.
U9 monitors the heartbeat. Q11 and Q12 control the coil supply. D7 clamps
the bypass coils. The blue D6 monitors the switched rail through R14.
ARM requires the fixture's independent pedal-release contact on J8.
Keep J8 open if the fixture cannot provide it. Never jumper J8.

Keep the generator disconnected. The earlier v2 bench results and production
exports apply only to the original design.

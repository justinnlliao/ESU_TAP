# ESU-TAP v3.1

**Unbuilt bench candidate.** Open [the KiCad 10 project](esu_tap_v3_1.kicad_pro)
in this checkout. It shares the [v3 libraries](../esu-tap-v3/libraries).
The eight relays serve CUT, COAG, bipolar and LigaSure. The outline, terminal
locations, channel GPIOs and watchdog heartbeat match v3. Use the **v3.1**
firmware profile for the new run, transfer and contact feedback lines.

Build from the repository root on the supported host with
`python3 software/esu.py build --board v3.1`. The PlatformIO environment
is `v3_1`. An older image leaves MCU_RUN undriven and the board inhibited.

Read the [relay power design, new parts and fixture checks](../RELAY_PERMIT.md).
The front ARM button and rear components require two-sided assembly.
U10 monitors the heartbeat. Q11 and Q12 control the coil supply. D8 clamps
the bypass coils. The blue D7 monitors the switched rail through R18.
ARM requires the fixture's independent pedal-release contact on J8.
Keep J8 open if the fixture cannot provide it. Never jumper J8.

Keep the generator disconnected. Do not use v3 manufacturing exports for v3.1.

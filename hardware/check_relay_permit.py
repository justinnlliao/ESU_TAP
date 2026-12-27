"""Check the KiCad 10 bench revisions and their pin assignments without saving boards."""

import argparse
import csv
from itertools import product
import math
import re
import json
from pathlib import Path
import subprocess
import tempfile
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parent


def flashes(film):
    """Read KiCad's metric D03 mask and paste apertures for these two boards."""
    apertures = {}
    result = []
    name = tool = None
    content = film.read_text(encoding="utf-8")
    if "%MOMM*" not in content or not re.search(r"%FSLAX\d6Y\d6\*", content):
        raise ValueError(f"Unexpected Gerber format in {film.name}")
    for line in content.splitlines():
        definition = re.match(r"%ADD(\d+)([a-zA-Z]+),([^*]+)", line)
        if definition:
            code, kind, dimensions = definition.groups()
            dims = list(map(float, dimensions.split("X")))
            if kind == "RoundRect":
                radius = dims[0]
                width = radius + max(map(abs, dims[1:9:2]))
                height = radius + max(map(abs, dims[2:9:2]))
            elif kind == "C":
                width = height = radius = dims[0] / 2
            elif kind in ("R", "O"):
                width, height = dims[0] / 2, dims[1] / 2
                radius = 0 if kind == "R" else min(width, height)
            else:
                raise ValueError(f"Unknown aperture {kind}")
            apertures[code] = (width, height, radius)
        select = re.match(r"D(\d+)\*", line)
        if select:
            tool = apertures[select[1]]
        component = re.match(r"%TO\.C,([^*]+)", line)
        if component:
            name = component[1]
        if "D03*" in line:
            point = re.match(r"X(-?\d+)Y(-?\d+)D03\*", line)
            if not point or not name or not tool:
                raise ValueError(f"Unrecognized flash in {film.name}: {line}")
            result.append((name, int(point[1]) / 1e6, int(point[2]) / 1e6, *tool))
    if not result:
        raise ValueError(f"No apertures found in {film.name}")
    return result


def check_assembly(run, design, folder):
    folder.mkdir()
    run("pcb", "export", "gerbers", "--layers", "F.Mask,B.Mask,F.Paste,B.Paste",
        "-o", str(folder) + "/", design.with_suffix(".kicad_pcb"))
    run("pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
        "-o", str(folder) + "/", design.with_suffix(".kicad_pcb"))
    run("sch", "export", "bom", "--fields", "Reference,Value,Footprint,LCSC,MPN",
        "-o", folder / "bom.csv", design.with_suffix(".kicad_sch"))
    with (folder / "bom.csv").open(encoding="utf-8-sig", newline="") as handle:
        parts = {row["Reference"]: row for row in csv.DictReader(handle)}
    # These boards use one via size. Check the actual 0.30 mm drill locations
    # against both sides, including same-net pads which pass clearance DRC.
    drills = []
    for path in folder.glob("*.drl"):
        content = path.read_text(encoding="utf-8")
        tools = set(re.findall(r"^T(\d+)C0\.30*$", content, re.M))
        selected = False
        for line in content.splitlines():
            if re.fullmatch(r"T\d+", line):
                selected = line[1:] in tools
            elif selected and line.startswith("X"):
                match = re.fullmatch(r"X(-?[\d.]+)Y(-?[\d.]+)", line)
                if not match:
                    raise ValueError(f"Unknown drill coordinate {line}")
                drills.append((float(match[1]), float(match[2])))
    if not drills:
        raise ValueError("No 0.30 mm via drills found")
    # Check the actual front paste artwork against the G6K-2F-Y top view.
    # The relays on these two boards are rotated by either +90 or -90 degrees.
    relays = {ref: [] for ref, p in parts.items() if 'G6K-2F-Y' in p['Footprint']}
    smd = set()
    for suffix in ("gtp", "gbp", "gts", "gbs"):
        for ref, x, y, w, h, radius in flashes(next(folder.glob("*." + suffix))):
            if suffix == "gtp" and ref in relays:
                if abs(w - .9) > 1e-5 or abs(h - .4) > 1e-5 or radius != 0:
                    raise ValueError(f"{ref} G6K pad dimensions differ from 1.8 by 0.8 mm")
                relays[ref].append((x, y))
            if suffix.endswith("p"):
                smd.add(ref)
            for dx, dy in drills:
                sx, sy = abs(dx - x) - w + radius, abs(dy - y) - h + radius
                gap = math.hypot(max(0, sx), max(0, sy)) - radius - 0.15
                if gap < 0.1 - 1e-6:
                    raise ValueError(f"Drill at {dx},{dy} within 0.1 mm of {ref} on {suffix}")
    count = 3 if design.name == 'esu_tap_v2_1' else 4
    if set(relays) != {f'U{i + 2}' for i in range(count)}:
        raise ValueError(f"Unexpected G6K relay set {sorted(relays)}")
    for ref, pads in relays.items():
        if len(pads) != 8:
            raise ValueError(f"{ref} requires eight paste apertures")
        xs, ys = zip(*pads)
        grid = {(round(x - min(xs), 4), round(y - min(ys), 4)) for x, y in pads}
        if not any(grid == set(product((0, 7), positions))
                   for positions in ((0, 3.2, 5.4, 7.6), (0, 2.2, 4.4, 7.6))):
            raise ValueError(f"{ref} G6K row spacing or pin pitch changed")
    missing = sorted(ref for ref in smd if not re.fullmatch(r"C\d+", parts[ref]["LCSC"]))
    if missing:
        raise ValueError(f"Missing SMD supplier codes: {missing}")
    print(f"{design.name} checked {len(drills)} via drills and {len(smd)} SMD supplier codes")
    return parts


def check_contacts(parts, channels):
    """Bounded DC model of the passive bench fixture, independent of relay timing."""
    # The pin checks below establish the direct copper and resistor topology.
    # Require the modeled resistance values in the actual exported BOM.
    values = {31: '105k', 38: '120k', 43: '1k'}
    for i in range(len(channels)):
        values.update({50 + i: '100', 54 + i: '2.2k', 58 + i: '10k', 62 + i: '10k'})
    for j in range(len(channels) - 1):
        values.update({66 + 2*j: '47k', 67 + 2*j: '1k'})
    for ref, value in values.items():
        if parts[f'R{ref}']['Value'] != value + ' 1%':
            raise ValueError(f'Wrong sense or interlock value at R{ref}')

    # Independent 1% errors. An unpowered high-Z receiver, no external bias.
    # The 25 mV budget includes comparator error, input bias and noise.
    # Treat the 5 ohm limit as total loop resistance, including shared returns.
    worst = math.inf
    for rail, a, b, c, d, load, pedal, command in product(
            (4.5, 5.5), *((.99, 1.01),)*4, (1e6, math.inf), (False, True), (False, True)):
        threshold = rail * d / (47*a + d)
        conductance = 1/load + int(command)/(100*b) + int(pedal)/5
        line = rail / (1 + 2200*c*conductance)
        # A second monopolar channel can lift the shared return. Bound by
        # one extra fully closed branch through the same five ohms.
        shared = rail * 5 / (2200*.99) if pedal else 0
        margin = (threshold - line - shared if pedal else line - threshold) - .025
        worst = min(worst, margin)
        if margin <= 0:
            raise ValueError('Bench pedal and command voltages overlap')
    print(f'Checked DC corners with {1000*worst:.1f} mV minimum modeled margin after allowance')


def check(cli, version, tmp):
    parent = ROOT / f"esu-tap-v{version}" / f"esu_tap_v{version}"
    design = ROOT / f"esu-tap-v{version}.1" / f"esu_tap_v{version}_1"

    def run(*args):
        subprocess.run([cli, *args], check=True)

    def pin_map(project):
        output = tmp / (project.name + ".xml")
        run("sch", "export", "netlist", "--format", "kicadxml", "-o", output,
            project.with_suffix(".kicad_sch"))
        return {
            f"{node.get('ref')}.{node.get('pin')}": net.get("name")
            for net in ElementTree.parse(output).findall("nets/net")
            for node in net.findall("node")
        }

    for mode, command, flags in [
        ("sch", "erc", []),
        ("pcb", "drc", ["--schematic-parity", "--refill-zones"]),
    ]:
        output = tmp / (mode + ".json")
        run(mode, command, *flags, "--format", "json", "-o", output,
            design.with_suffix(".kicad_" + mode))
        report = json.loads(output.read_text(encoding="utf-8"))
        sections = report["sheets"] if mode == "sch" else [report]
        issues = [item for section in sections for item in section["violations"]]
        failures = [i for i in issues if i["severity"] == "error"]
        if mode == "pcb":
            failures.extend(report["schematic_parity"])
            failures.extend(report["unconnected_items"])
        if failures:
            raise ValueError(f"{design.name} {command} failed\n{failures}")
        print(f"{design.name} {command} passed with {len(issues)} advisories")

    parts = check_assembly(run, design, tmp / design.name)
    old = pin_map(parent)
    new = pin_map(design)
    watchdog = f"U{version + 7}"
    raw = {"D1.1", "C2.2", "C3.2"}
    channels = ("CUT", "COAG", "BI", "LIGA")[:version + 1]
    domains = ("MONO", "BI", "LIGA")[:version]
    removed = {"Q1", f"D{version + 3}", f"D{version + 5}", f"D{2 * version + 7}",
               "D14", "D15", "D16", "J8"}
    removed.update(f"U{i}" for i in range(version + 3, 2 * version + 4))
    removed.update(f"R{i}" for i in range(2 * version + 4, 4 * version + 6))
    if removed & set(parts):
        raise ValueError(f"Unexpected transfer or obsolete parts: {removed & set(parts)}")
    changes = {
        watchdog + ".3": "/MCU_RUN", "U1.J2_7": "/MCU_RUN",
        "U1.J2_4": "/PERMIT", "U1.J3_10": "/PWR_BAD",
    }
    feedback = ("J2_3", "J2_15", "J3_12", "J3_13")
    for i, channel in enumerate(channels):
        changes[f"U{i + 2}.5"] = changes["U1." + feedback[i]] = f"/{channel}_FB"
        changes[f"U{i + 2}.6"] = "GND"
        changes[f"U{i + 2}.4"] = f"/{channel}_CMD"

    for pin, original in old.items():
        if pin.split('.')[0] in removed:
            continue
        expected = changes.get(pin, original)
        if pin in raw:
            expected = "/RAW_5V"
        elif pin == watchdog + ".1":
            expected = "/WD_OK"
        elif pin == "F1.2":
            expected = "/FUSED_IN"
        elif original.endswith("_PED_COM"):
            expected = original.replace("_PED_COM", "_GEN_COM")
        elif original.endswith("_EXT"):
            expected = "/GEN_" + original[1:-4]
        if new.get(pin) != expected:
            raise ValueError(f"{pin} expected {expected}, got {new.get(pin)}")

    def exact(net, expected):
        actual = {pin for pin, name in new.items() if name == net}
        if actual != expected:
            raise ValueError(f"{net} missing {expected - actual}, extra {actual - expected}")

    coils = {f"U{n}.1" for n in range(2, 2 + len(channels))}
    diodes = {f"D{n}.1" for n in range(2, 2 + len(channels))}
    exact("+5V", coils | diodes | {f"R{4 * version + 6}.1",
                                  "C16.1", "Q12.3", "D21.1"})
    exact("/FUSED_IN", {"F1.2", "Q11.3"})
    exact("/RAW_5V", raw | {"Q11.2", "Q12.2", "C15.1", "R31.1", "R37.1", "R38.1"}
          | {f"U{16 + j}.1" for j in range(version)} | {f"C{20 + 4*j}.1" for j in range(version)})
    exact("/GATE_COIL", {"Q12.1", "Q13.3", "R37.2"})
    exact("/OV_DIV", {"R38.2", "R39.1", "U14.4"})
    exact("/VIN_DIV", {"R31.2", "R32.1", "U11.5"})
    exact("/WD_OK", {watchdog + ".1", "U11.3"})
    exact("/WATCHDOG", {"R1.1", "U1.J2_12", watchdog + ".4", "U12.3"})
    exact("/HEALTH", {"U11.1", "R33.1", "U12.1", "U14.6", "U15.13"})
    exact("/HEARTBEAT", {"U12.5", "R43.1"})
    exact("/IDLE", {"U13.1", "R40.1"})
    exact("/ARM_IDLE", {"R40.2", "R41.1", "U12.12"})
    exact("/BUTTON", {"SW1.2", "R34.1"})
    exact("/ARM", {"R34.2", "R35.1", "C12.1", "U12.11"})
    exact("/MCU_RUN", {watchdog + ".3", "U1.J2_7", "R42.1"})
    exact("/PERMIT", {"U12.9", "R36.1", "Q13.1", "U1.J2_4"})
    exact("/PWR_BAD", {"U15.12", "U1.J3_10"})
    exact("/ALL_CLEAR", {"U13.13", "U15.11"})
    exact("/ANY_DOWN", {"U15.10", "Q14.1"})
    exact("/CLEAR_N", {"U12.13", "R43.2", "Q14.3"})
    for j, dom in enumerate(domains):
        isolator, comparator = 16 + j, 20 + j
        if (parts[f"U{isolator}"]["MPN"] != "ADUM5242ARZ-RL7"
                or parts[f"U{comparator}"]["MPN"] != "MCP6562-E/SN"):
            raise ValueError(f"Unexpected monitor for {dom}")
        caps = [f"C{21 + 4*j + k}" for k in range(3)]
        high = {f"U{isolator}.8", f"U{comparator}.8", f"R{66 + 2*j}.1"}
        low = {f"U{isolator}.5", f"U{comparator}.4", f"R{67 + 2*j}.2"}
        high.update(cap + ".1" for cap in caps)
        low.update(cap + ".2" for cap in caps)
        for i in ((0, 1) if j == 0 else (j + 1,)):
            high.add(f"R{54 + i}.1")
            low.add(f"U{i + 2}.3")
        for jack in ((1, 3), (2, 4), (6, 7))[j]:
            low.update({f"J{jack}.1", f"J{jack}.{3 if j else 4}"})
        if j:
            low.add(f"U{comparator}.5")
            exact(f"/{dom}_SPARE", {f"U{isolator}.6", f"U{comparator}.7"})
        exact(f"/{dom}_BIAS", high)
        exact(f"/{dom}_GEN_COM", low)
        exact(f"/{dom}_REF", {f"R{66 + 2*j}.2", f"R{67 + 2*j}.1",
                              f"U{comparator}.2", f"U{comparator}.6"})
        if new[f"U{isolator}.4"] != "GND" or new[f"C{20 + 4*j}.2"] != "GND":
            raise ValueError(f"Monitor supply return error for {dom}")

    for i, channel in enumerate(channels):
        j = max(0, i - 1)
        term = ("J1.2 J3.2", "J1.3 J3.3", "J2.2 J4.2", "J6.2 J7.2")[i]
        exact(f"/GEN_{channel}", set(term.split()) | {f"R{n + i}.1" for n in (50, 58)}
              | {f"R{54 + i}.2"})
        exact(f"/{channel}_CMD", {f"U{i + 2}.4", f"R{50 + i}.2"})
        exact(f"/{channel}_IN", {f"U{20 + j}.{5 if i == 1 else 3}", f"R{58 + i}.2"})
        exact(f"/{channel}_HI", {f"U{20 + j}.{7 if i == 1 else 1}", f"U{16 + j}.{6 if i == 1 else 7}"})
        exact(f"/{channel}_OPEN", {f"U{16 + j}.{3 if i == 1 else 2}", f"R{62 + i}.1",
                                   f"U15.{(1, 3, 5, 9)[i]}"})
        sense_pin = ("J2_6", "J2_5", "J3_11", "J2_9")[i]
        exact(f"/{channel}_SENSE", {f"U1.{sense_pin}", f"U15.{(2, 4, 6, 8)[i]}", f"U13.{9 + i}"})
        exact(f"/{channel}_FB", {f"U{i + 2}.5", "U1." + feedback[i], f"R{44 + i}.1"})
        if new[f"U{i + 2}.6"] != "GND" or new[f"R{44 + i}.2"] != "+3V3" or new[f"R{62 + i}.2"] != "GND":
            raise ValueError(f"Invalid feedback or default inhibit on {channel}")
    if version == 2 and (new["U13.12"] != "GND" or new["U15.9"] != "GND"):
        raise ValueError("Unused v2.1 inputs must be grounded")
    for pin, net in {
        "U13.2": "/COAG_CTRL", "U13.3": "/CUT_CTRL", "U13.4": "/BI_CTRL",
        "U13.5": "/LIGA_CTRL" if version == 3 else "GND",
        **dict.fromkeys("SW1.1 U11.6 U12.2 U12.4 U12.10 U12.14 U13.14 U14.3 U14.5 U15.14 R33.2 C19.1 C18.1".split(), "+3V3"),
        **dict.fromkeys("U11.2 U12.7 U13.7 U14.2 U15.7 Q14.2 R32.2 R35.2 R36.2 R39.2 R41.2 Q11.1 Q13.2 D21.2 R42.2 C18.2 C19.2".split(), "GND"),
    }.items():
        if new.get(pin) != net:
            raise ValueError(f"{pin} expected {net}, got {new.get(pin)}")
    check_contacts(parts, channels)
    print(f"{design.name} checked {len(old)} parent pin assignments, {len(channels)} direct paths and {len(coils)} coil feeds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", default="kicad-cli")
    with tempfile.TemporaryDirectory() as folder:
        cli_path = parser.parse_args().cli
        for revision in (2, 3):
            check(cli_path, revision, Path(folder))

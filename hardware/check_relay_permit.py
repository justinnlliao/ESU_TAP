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
    smd = set()
    for suffix in ("gtp", "gbp", "gts", "gbs"):
        for ref, x, y, w, h, radius in flashes(next(folder.glob("*." + suffix))):
            if suffix.endswith("p"):
                smd.add(ref)
            for dx, dy in drills:
                sx, sy = abs(dx - x) - w + radius, abs(dy - y) - h + radius
                gap = math.hypot(max(0, sx), max(0, sy)) - radius - 0.15
                if gap < 0.1 - 1e-6:
                    raise ValueError(f"Drill at {dx},{dy} within 0.1 mm of {ref} on {suffix}")
    missing = sorted(ref for ref in smd if not re.fullmatch(r"C\d+", parts[ref]["LCSC"]))
    if missing:
        raise ValueError(f"Missing SMD supplier codes: {missing}")
    print(f"{design.name} checked {len(drills)} via drills and {len(smd)} SMD supplier codes")


def check_contacts(pins, channels):
    """Ideal G6K contacts only. No pickup skew, bounce, welds, cable or load model."""
    count = len(channels)
    limit = 1 << count

    def connected(drive, bypass_coils, pedals, switches):
        groups = {}

        def link(a, b):
            joined = groups.get(a, {a}) | groups.get(b, {b})
            for node in joined:
                groups[node] = joined

        coils = drive | (bypass_coils << count)
        for i in range(count * 2):
            ref = f"U{i + 2}."
            picked = coils & (1 << i)
            link(pins[ref + "3"], pins[ref + ("4" if picked else "2")])
            link(pins[ref + "6"], pins[ref + ("5" if picked else "7")])
        for i, channel in enumerate(channels):
            if pedals & (1 << i):
                link(f"/{channel}_EXT", f"/{returns[i]}_PED_COM")
            if switches:
                link(pins[f"U15.{(3, 6, 11, 14)[i]}"], pins[f"U15.{(2, 7, 10, 15)[i]}"])
        return groups

    returns = ("MONO", "MONO", "BI", "LIGA")
    for commands, pedals, permit in product(range(limit), range(limit), (False, True)):
        graph = connected(commands if permit else 0, limit - 1 if permit else 0, pedals, permit)
        for i, channel in enumerate(channels):
            terminal = graph.get(f"/GEN_{channel}", set())
            active = f"/{returns[i]}_GEN_COM" in terminal
            sensed = "GND" in graph.get(f"/{channel}_ISO", set())
            contact = "GND" in graph.get(f"/{channel}_FB", set())
            if (active != bool((commands if permit else pedals) & (1 << i))
                    or sensed != bool(permit and pedals & (1 << i))
                    or contact != bool(permit and commands & (1 << i))
                    or "GND" in terminal or f"/{channel}_ISO" in terminal):
                raise ValueError(f"Contact path error on {channel} at {commands}, {pedals}, {permit}")

    # Evaluate either switch state for every combination of bypass relay positions.
    # This guarantee is specific to released pedals and mutually exclusive throws.
    sense_nets = {f"/{ch}_{suffix}" for ch in channels for suffix in ("PICK", "ISO")}
    for position, switches in product(range(limit), (False, True)):
        graph = connected(0, position, 0, switches)
        for channel in channels:
            if graph.get(f"/GEN_{channel}", set()) & sense_nets:
                raise ValueError(f"Generator-to-sense overlap on {channel} at {position}")
    print(f"Checked {2 * limit**2} settled states and {2 * limit} released-pedal transfer cases")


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

    check_assembly(run, design, tmp / design.name)
    old = pin_map(parent)
    new = pin_map(design)
    watchdog = f"U{version + 7}"
    raw = {"D1.1", "C2.2", "C3.2"}
    removed = {f"D{version + 3}.1", f"D{version + 3}.2"}
    channels = ("CUT", "COAG", "BI", "LIGA")[:version + 1]
    sense_resistors = {
        channel: f"R{8 + 2 * (version - 2) + 2 * index}.1"
        for index, channel in enumerate(channels)
    }
    sense_inputs = dict(zip(sense_resistors.values(), channels))
    common = f"U{version + 4}"
    changes = {
        watchdog + ".3": "/MCU_RUN", "U1.J2_7": "/MCU_RUN",
        common + ".5": "/PERMIT", common + ".6": "/TRANSFER_OK", "U1.J2_4": "/TRANSFER_OK",
    }
    feedback = ("J2_3", "J2_15", "J3_12", "J3_13")
    transfers = (f"U{version + 3}.4", f"U{version + 3}.5", f"U{version + 5}.4", f"U{version + 6}.4")
    protections = (f"D{2 * version + 7}.1", "D14.1", "D15.1", "D16.1")
    for i, channel in enumerate(channels):
        changes[protections[i]] = changes[transfers[i]] = f"/{channel}_PICK"
        changes[f"U{i + 2}.5"] = changes["U1." + feedback[i]] = f"/{channel}_FB"
        changes[f"U{i + 2}.6"] = "GND"

    for pin, original in old.items():
        if pin in removed:
            if pin in new:
                raise ValueError(f"Replaced series diode is still present at {pin}")
            continue
        expected = changes.get(pin, original)
        if pin in raw:
            expected = "/RAW_5V"
        elif pin in {"Q1.1", watchdog + ".1"}:
            expected = "/WD_OK"
        elif pin == "F1.2":
            expected = "/FUSED_IN"
        elif pin in sense_inputs:
            expected = f"/{sense_inputs[pin]}_ISO"
        if new.get(pin) != expected:
            raise ValueError(f"{pin} expected {expected}, got {new.get(pin)}")

    def exact(net, expected):
        actual = {pin for pin, name in new.items() if name == net}
        if actual != expected:
            raise ValueError(f"{net} missing {expected - actual}, extra {actual - expected}")

    coils = {f"U{n}.1" for n in range(2, 2 + 2 * len(channels))}
    diodes = {f"D{n}.1" for n in range(2, 2 + len(channels))}
    exact("+5V", coils | diodes | {f"D{version + 5}.1", f"R{4 * version + 6}.1",
                                  "C16.1", "Q12.3", "D21.1"})
    exact("/FUSED_IN", {"F1.2", "Q11.3"})
    exact("/RAW_5V", raw | {"Q11.2", "Q12.2", "C15.1", "R31.1", "R37.1", "R38.1"})
    exact("/GATE_COIL", {"Q12.1", "Q13.3", "R37.2"})
    exact("/OV_DIV", {"R38.2", "R39.1", "U14.4"})
    exact("/VIN_DIV", {"R31.2", "R32.1", "U11.5"})
    exact("/WD_OK", {"Q1.1", watchdog + ".1", "U11.3"})
    exact("/WATCHDOG", {"R1.1", "U1.J2_12", watchdog + ".4", "U12.3"})
    exact("/HEALTH", {"U11.1", "R33.1", "U12.1", "U14.6"})
    exact("/HEARTBEAT", {"U12.5", "U12.13"})
    exact("/IDLE", {"U13.1", "J8.1"})
    exact("/IDLE_CONTACT", {"J8.2", "R40.1"})
    exact("/ARM_IDLE", {"R40.2", "R41.1", "U12.12"})
    exact("/BUTTON", {"SW1.2", "R34.1"})
    exact("/ARM", {"R34.2", "R35.1", "C12.1", "U12.11"})
    sense_enables = {"U15.1", "U15.8", "U15.9"}
    if version == 3:
        sense_enables.add("U15.16")
    elif new.get("U15.16") != "GND":
        raise ValueError("Unused v2.1 sense channel must stay off")
    exact("/MCU_RUN", {watchdog + ".3", "U1.J2_7", "R42.1"})
    exact("/PERMIT", {"U12.9", "R36.1", "Q13.1", common + ".5"})
    exact("/TRANSFER_OK", {common + ".6", "U1.J2_4", "R43.1"} | sense_enables)
    for i, channel in enumerate(channels):
        ext = f"/{channel}_EXT"
        exact(ext, {pin for pin, name in old.items()
                    if name == ext and pin not in (sense_resistors[channel], protections[i])})
        exact(f"/{channel}_PICK", {f"U15.{(3, 6, 11, 14)[i]}", transfers[i], protections[i]})
        exact(f"/{channel}_ISO", {f"U15.{(2, 7, 10, 15)[i]}", sense_resistors[channel]})
        exact(f"/{channel}_FB", {f"U{i + 2}.5", "U1." + feedback[i], f"R{44 + i}.1"})
        if new[f"U{i + 2}.6"] != "GND" or new[f"R{44 + i}.2"] != "+3V3":
            raise ValueError(f"Invalid feedback contact or pull-up on {channel}")
    for pin, net in {
        "U13.2": "/COAG_CTRL", "U13.3": "/CUT_CTRL", "U13.4": "/BI_CTRL",
        "U13.5": "/LIGA_CTRL" if version == 3 else "GND",
        **dict.fromkeys("SW1.1 U11.6 U12.2 U12.4 U12.10 U12.14 U13.14 U14.3 U14.5 U15.13 R33.2 C19.1".split(), "+3V3"),
        **dict.fromkeys("U11.2 U12.7 U13.7 U13.9 U13.10 U13.11 U13.12 U14.2 U15.4 U15.5 R32.2 R35.2 R36.2 R39.2 R41.2 Q11.1 Q13.2 D21.2 R42.2 R43.2 C19.2".split(), "GND"),
    }.items():
        if new.get(pin) != net:
            raise ValueError(f"{pin} expected {net}, got {new.get(pin)}")
    check_contacts(new, channels)
    print(f"{design.name} checked {len(old)} original pins and {len(coils)} coil feeds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", default="kicad-cli")
    with tempfile.TemporaryDirectory() as folder:
        cli_path = parser.parse_args().cli
        for revision in (2, 3):
            check(cli_path, revision, Path(folder))

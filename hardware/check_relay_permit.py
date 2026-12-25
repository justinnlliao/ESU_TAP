"""Check the KiCad 10 bench revisions and their pin assignments without saving boards."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parent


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

    old = pin_map(parent)
    new = pin_map(design)
    watchdog = f"U{version + 7}"
    raw = {"D1.1", f"D{version + 3}.1", "C2.2", "C3.2"}
    for pin, original in old.items():
        expected = original
        if pin in raw:
            expected = "/RAW_5V"
        elif pin in {"Q1.1", watchdog + ".1"}:
            expected = "/WD_OK"
        if new.get(pin) != expected:
            raise ValueError(f"{pin} expected {expected}, got {new.get(pin)}")

    def exact(net, expected):
        actual = {pin for pin, name in new.items() if name == net}
        if actual != expected:
            raise ValueError(f"{net} missing {expected - actual}, extra {actual - expected}")

    channels = version + 1
    coils = {f"U{n}.1" for n in range(2, 2 + 2 * channels)}
    diodes = {f"D{n}.1" for n in range(2, 2 + channels)}
    exact("+5V", coils | diodes | {f"D{version + 5}.1", f"R{4 * version + 6}.1",
                                  "C16.1", "U14.5", "U14.6"})
    exact("/RAW_5V", raw | {"U14.1", "C15.1", "R31.1"})
    exact("/VIN_DIV", {"R31.2", "R32.1", "U11.5"})
    exact("/WD_OK", {"Q1.1", watchdog + ".1", "U11.3"})
    exact("/WATCHDOG", {"R1.1", "U1.J2_12", watchdog + ".4", "U12.3"})
    exact("/HEALTH", {"U11.1", "R33.1", "U12.1"})
    exact("/HEARTBEAT", {"U12.5", "U12.13"})
    exact("/IDLE", {"U13.1", "U12.12"})
    exact("/BUTTON", {"SW1.2", "R34.1"})
    exact("/ARM", {"R34.2", "R35.1", "C12.1", "U12.11"})
    exact("/PERMIT", {"U12.9", "R36.1", "U14.3"})
    for pin, net in {
        "U13.2": "/COAG_CTRL", "U13.3": "/CUT_CTRL", "U13.4": "/BI_CTRL",
        "U13.5": "/LIGA_CTRL" if version == 3 else "GND",
        **dict.fromkeys("SW1.1 U11.6 U12.2 U12.4 U12.10 U12.14 U13.14 R33.2".split(), "+3V3"),
        **dict.fromkeys("U11.2 U12.7 U13.7 U13.9 U13.10 U13.11 U13.12 U14.2 R32.2 R35.2 R36.2".split(), "GND"),
    }.items():
        if new.get(pin) != net:
            raise ValueError(f"{pin} expected {net}, got {new.get(pin)}")
    print(f"{design.name} checked {len(old)} original pins and {len(coils)} coil feeds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", default="kicad-cli")
    with tempfile.TemporaryDirectory() as folder:
        cli_path = parser.parse_args().cli
        for revision in (2, 3):
            check(cli_path, revision, Path(folder))

"""Assign 3D models to the V1 footprints for the KiCad 3D viewer and STEP export.

Writes a (model ...) entry into every matching footprint of both boards and of
both project footprint libraries. Existing model entries are replaced, so the
script can run again after the boards are regenerated.

A1 (M8 socket, harnesses, antenna, screws) and A2 (enclosure) are board-only DNP models. Disable models
excluded from POS in the viewer for a board-only view.

Usage: python hardware/v1/3d/assign_models.py
"""

import os
import re
import sys
import uuid
from pathlib import Path

V1 = Path(os.environ.get('PCB_V1_OUTPUT', Path(__file__).resolve().parent.parent))
LIB = "${KICAD8_3DMODEL_DIR}/"
XIAO = "${KIPRJMOD}/../3d/XIAO-ESP32S3.step"

# footprint: (model path, offset xyz in mm, rotation xyz in degrees)
# Offsets use KiCad's 3D frame: x right, y up (opposite to the footprint y), z up.
COMMON = {
    "R0603": (LIB + "Resistor_SMD.3dshapes/R_0603_1608Metric.step", (0, 0, 0), (0, 0, 0)),
    "R0805": (LIB + "Resistor_SMD.3dshapes/R_0805_2012Metric.step", (0, 0, 0), (0, 0, 0)),
    "C0603": (LIB + "Capacitor_SMD.3dshapes/C_0603_1608Metric.step", (0, 0, 0), (0, 0, 0)),
    "SOT23": (LIB + "Package_TO_SOT_SMD.3dshapes/SOT-23.step", (0, 0, 0), (0, 0, 0)),
    "SC70_6": (LIB + "Package_TO_SOT_SMD.3dshapes/SOT-363_SC-70-6.step", (0, 0, 0), (0, 0, 0)),
    # VSSOP-8 3x3 mm has the body and pitch of TSSOP-8 3x3 mm.
    "VSSOP8": (LIB + "Package_SO.3dshapes/TSSOP-8_3x3mm_P0.65mm.step", (0, 0, 0), (0, 0, 0)),
    "SOD323": (LIB + "Diode_SMD.3dshapes/D_SOD-323.step", (0, 0, 0), (0, 0, 0)),
    "SOD123": (LIB + "Diode_SMD.3dshapes/D_SOD-123.step", (0, 0, 0), (0, 0, 0)),
    "LGA14": (LIB + "Package_LGA.3dshapes/LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y.step", (0, 0, 0), (0, 0, 0)),
    # Placeholder parts: generic headers until the connectors are selected.
    "Port_2x06": (LIB + "Connector_PinHeader_1.27mm.3dshapes/PinHeader_2x06_P1.27mm_Vertical.step", (-0.635, 3.175, 0), (0, 0, 0)),
    "Speed_5": (LIB + "Connector_PinHeader_2.00mm.3dshapes/PinHeader_1x05_P2.00mm_Vertical.step", (0, 4, 0), (0, 0, 0)),
    "UART_3": (LIB + "Connector_PinHeader_1.27mm.3dshapes/PinHeader_1x03_P1.27mm_Vertical.step", (-1.27, 0, 0), (0, 0, -90)),
}
BOARD = {
    "carrier": {
        **COMMON,
        # Seeed XIAO ESP32S3 v2 model: centred on the footprint, USB-C towards +x.
        "XIAO_S3": (XIAO, (-1.804, -6.112, 0.25), (-90, 0, 0)),
        **{
            name: (LIB + path + ".step", (0, 0, 0), (0, 0, 0))
            for name, path in {
                "PicoBlade5": "Connector_Molex.3dshapes/Molex_PicoBlade_53398-0571_1x05-1MP_P1.25mm_Vertical",
                "PicoBlade6": "Connector_Molex.3dshapes/Molex_PicoBlade_53398-0671_1x06-1MP_P1.25mm_Vertical",
                "R0402": "Resistor_SMD.3dshapes/R_0402_1005Metric",
                "R1206": "Resistor_SMD.3dshapes/R_1206_3216Metric",
                "C0402": "Capacitor_SMD.3dshapes/C_0402_1005Metric",
                "C1206": "Capacitor_SMD.3dshapes/C_1206_3216Metric",
                "L2520": "Inductor_SMD.3dshapes/L_1008_2520Metric",
                "SOD123F": "Diode_SMD.3dshapes/D_SOD-123F",
                "SC70_5": "Package_TO_SOT_SMD.3dshapes/SOT-353_SC-70-5",
                "WSON10_DSK": "Package_SON.3dshapes/WSON-10-1EP_2.5x2.5mm_P0.5mm_EP1.2x2mm",
                "QFN16_RGT": "Package_DFN_QFN.3dshapes/QFN-16-1EP_3x3mm_P0.5mm_EP1.7x1.7mm",
                "USON10_DQA": "Package_SON.3dshapes/USON-10_2.5x1.0mm_P0.5mm",
                "TSSOP28": "Package_SO.3dshapes/TSSOP-28_4.4x9.7mm_P0.65mm",
            }.items()
        },
        "SD_NAND": ("${KIPRJMOD}/../3d/sd_nand.step", (0, 0, 0), (0, 0, 0)),
    },
    "vibration": {
        **COMMON,
        # Hirose DF40 plug on the underside; KiCad mirrors the model with the flipped footprint.
        "DF40_Plug_12": ("${KIPRJMOD}/../3d/df40_plug_12.step", (0, 0, 0), (0, 0, 0)),
    },
}

MODEL = re.compile(r'\s*\(model "[^"]*"\s*\(offset\s*\(xyz[^)]*\)\s*\)\s*\(scale\s*\(xyz[^)]*\)\s*\)\s*\(rotate\s*\(xyz[^)]*\)\s*\)\s*\)')


def xyz(v):
    return " ".join(f"{x:g}" for x in v)


def eol(path):
    return "\r\n" if b"\r\n" in path.read_bytes() else "\n"


def model(entry, indent):
    path, offset, rotate = entry
    i = indent
    return (f"{i}(model \"{path}\"\n{i}\t(offset\n{i}\t\t(xyz {xyz(offset)})\n{i}\t)\n"
            f"{i}\t(scale\n{i}\t\t(xyz 1 1 1)\n{i}\t)\n{i}\t(rotate\n{i}\t\t(xyz {xyz(rotate)})\n{i}\t)\n{i})\n")


def patch_pcb(path, models):
    lines = path.read_text("utf8").split("\n")
    out, count, i = [], 0, 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r'\t\(footprint "V1:([^"]+)"', line)
        if not m:
            out.append(line)
            i += 1
            continue
        end = lines.index("\t)", i)
        block = "\n".join(lines[i:end]) + "\n"
        block = MODEL.sub("", block).rstrip("\n") + "\n"
        if m.group(1) in models:
            block += model(models[m.group(1)], "\t\t")
            count += 1
        out.extend(block.rstrip("\n").split("\n"))
        out.append("\t)")
        i = end + 1
    path.write_text("\n".join(out), "utf8", newline=eol(path))
    return count


def patch_library(folder, models):
    count = 0
    for name, entry in models.items():
        f = folder / f"{name}.kicad_mod"
        if not f.exists():
            continue
        text = MODEL.sub("", f.read_text("utf8")).rstrip()
        assert text.endswith(")"), f
        path, offset, rotate = entry
        text = (text[:-1] + f' (model "{path}" (offset (xyz {xyz(offset)})) (scale (xyz 1 1 1))'
                f" (rotate (xyz {xyz(rotate)}))))\n")
        f.write_text(text, "utf8", newline=eol(f))
        count += 1
    return count


ACCESSORIES = "${KIPRJMOD}/../3d/accessories/"      # written by make_accessories.py and carrier_fit.py
HARNESS = ["m8-socket", "p4-harness", "p1-harness", "p2-harness", "antenna", "screws"]
OUTSIDE = ["m8-plug", "usb-cap"]                    # only in renders, see render_blender.py
ENCLOSURE = "${KIPRJMOD}/../3d/enclosure/"
ASSEMBLY = {
    # All accessories share the original case datum at the carrier underside.
    "Assembly_Harness": ("A1", "M8 socket, harnesses, antenna and screws", "board_only exclude_from_pos_files exclude_from_bom dnp",
                         [(ACCESSORIES + name + ".step", None, (0, 0, -1.6), (1, 1, 1)) for name in HARNESS]),
    "Assembly_Enclosure": ("A2", "GSV-32L4 enclosure", "board_only exclude_from_pos_files exclude_from_bom dnp",
                           [(ACCESSORIES + "case.step", 0.35, (0, 0, -1.6), (1, 1, 1)),
                            (ENCLOSURE + "case_lid.step", 0.3, (0, 0, -1.6), (1, 1, 1)),
                            (ENCLOSURE + "case_gasket_screws.step", 0.6, (0, 0, -1.6), (1, 1, 1))]),
}


def assembly_models(models, i):
    out = ""
    for path, opacity, offset, scale in models:
        op = f"{i}\t(opacity {opacity:g})\n" if opacity is not None else ""
        out += (f"{i}(model \"{path}\"\n{op}{i}\t(offset\n{i}\t\t(xyz {xyz(offset)})\n{i}\t)\n"
                f"{i}\t(scale\n{i}\t\t(xyz {xyz(scale)})\n{i}\t)\n{i}\t(rotate\n{i}\t\t(xyz 0 0 0)\n{i}\t)\n{i})\n")
    return out


def assembly_footprint(name, ref, value, attr, models, at):
    def uid(k):
        return uuid.uuid5(uuid.NAMESPACE_URL, f"v1-assembly-{name}-{k}")
    # Hidden fields in the board middle, so that they do not widen the board bounding box.
    font = "(effects (font (size 0.5 0.5) (thickness 0.1)))"
    field = "27 15 0"  # relative to the footprint, like the library copy
    head = f'(footprint "{name}"' if at is None else f'(footprint "V1:{name}"'
    pos = "" if at is None else f"\t\t(at {at})\n"
    return (f"\t{head}\n\t\t(layer \"F.Cu\")\n\t\t(uuid \"{uid('fp')}\")\n{pos}"
            f"\t\t(property \"Reference\" \"{ref}\" (at {field}) (layer \"F.Fab\") (hide yes) (uuid \"{uid('ref')}\") {font})\n"
            f"\t\t(property \"Value\" \"{value}\" (at {field}) (layer \"F.Fab\") (hide yes) (uuid \"{uid('val')}\") {font})\n"
            f"\t\t(attr {attr})\n" + assembly_models(models, "\t\t") + "\t)")


def patch_assembly(board, folder):
    text = board.read_text("utf8")
    text = re.sub(r'\t\(footprint "V1:Assembly_.*?\n\t\)\n', "", text, flags=re.S).rstrip()
    assert text.endswith(")")
    blocks = [assembly_footprint(n, *v, at="100 80") for n, v in ASSEMBLY.items()]
    board.write_text(text[:-1].rstrip() + "\n" + "\n".join(blocks) + "\n)\n", "utf8", newline=eol(board))
    for n, v in ASSEMBLY.items():
        lib = folder / f"{n}.kicad_mod"
        lib.write_text("(footprint \"" + n + "\" (version 20240108) (generator \"assign_models\")\n"
                       + assembly_footprint(n, *v, at=None).split("\n", 1)[1] + "\n", "utf8", newline="\n")
    return len(blocks)


if __name__ == "__main__":
    for board in sys.argv[1:] or BOARD:
        models = BOARD[board]
        n = patch_pcb(V1 / board / f"{board}.kicad_pcb", models)
        k = patch_library(V1 / board / "V1.pretty", models)
        print(f"{board}: {n} footprints on the board, {k} library footprints")
        if board == "carrier":
            print("carrier:", patch_assembly(V1 / board / f"{board}.kicad_pcb", V1 / board / "V1.pretty"), "assembly footprints")

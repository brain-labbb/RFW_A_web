#!/usr/bin/env python3
"""Package the precompiled editing grid for the web edit section.

Reads the 304 raw GLBs produced by ``build_editing_grid.py``, compresses them
with Meshopt (names, materials and node graph preserved -- no flatten/join/
palette/simplify), computes one shared camera frame per (component, count)
bucket, extracts short real source fragments for every level, and writes the
public model tree plus ``public/data/editing.json``.

    python3 scripts/prepare_editing_grid.py \
        --grid-root /tmp/rfw-editing-grid \
        --generators-root /tmp/rfw_art

One GLB per (component, count, size) combination; there is no separate BEFORE
asset -- the viewer shows a single config, as in CAS.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from editing_grid import OBJECT_ORDER, SHOWCASES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
GLTF_TRANSFORM = ROOT / "node_modules" / ".bin" / "gltf-transform"

COMMIT = "8dca3a5e329f6a81d5d4c492174eb10152200316"
GH_BASE = (
    "https://github.com/RoboFlywheel-com/RoboFlywheel-Articulation/blob/"
    f"{COMMIT}/specific_editing/generators/source/"
)

META = {
    "cabinet_paper_showcase": {
        "name": "Side-hinged cabinet",
        "tagline": "Door module, door count and carcass width share one carcass.",
        "code_key": "cabinet",
        "kind_noun": "door",
    },
    "fence": {
        "name": "Modular fence line",
        "tagline": "Infill, panel count and panel length chain through the same hinge hardware.",
        "code_key": "fence",
        "kind_noun": "panel",
    },
    "ferris_wheel": {
        "name": "Ferris wheel",
        "tagline": "Gondola module, gondola count and rim radius are co-solved for clearance.",
        "code_key": "ferris_wheel",
        "kind_noun": "gondola",
    },
    "playground_chair_swing_carousel": {
        "name": "Chair carousel",
        "tagline": "Seat module, chair count and ring radius mount on one rotor.",
        "code_key": "carousel",
        "kind_noun": "chair",
    },
    "table_football": {
        "name": "Foosball table",
        "tagline": "Support form, player rods and cabinet length share one pitch.",
        "code_key": "table_football",
        "kind_noun": "rod",
    },
}

# ---------------------------------------------------------------------------
# Material axes: applied at runtime to the AFTER model only. Keeping finishes
# out of the geometry grid is what holds the build at 304 GLBs.
# ---------------------------------------------------------------------------

WOOD = {"color": [0.29, 0.12, 0.055, 1.0], "metallic": 0.0, "roughness": 0.42}
ALUMINIUM = {"color": [0.63, 0.67, 0.71, 1.0], "metallic": 0.86, "roughness": 0.24}
RED_ENAMEL = {"color": [0.82, 0.15, 0.1, 1.0], "metallic": 0.05, "roughness": 0.30}
WARM_WHITE = {"color": [0.88, 0.86, 0.79, 1.0], "metallic": 0.0, "roughness": 0.34}
TEAL = {"color": [0.06, 0.36, 0.38, 1.0], "metallic": 0.05, "roughness": 0.30}
GALVANISED = {"color": [0.66, 0.69, 0.72, 1.0], "metallic": 0.80, "roughness": 0.38}
FOREST = {"color": [0.13, 0.29, 0.17, 1.0], "metallic": 0.15, "roughness": 0.35}
SIGNAL_RED = {"color": [0.78, 0.12, 0.1, 1.0], "metallic": 0.10, "roughness": 0.33}
GLOSS_BLACK = {"color": [0.045, 0.045, 0.05, 1.0], "metallic": 0.2, "roughness": 0.22}


def rule(prefixes, params):
    return {"prefixes": prefixes, **params}


MATERIALS = {
    "cabinet_paper_showcase": [
        {"id": "as_built", "label": "Oak", "swatch": [0.56, 0.42, 0.28]},
        {"id": "walnut", "label": "Walnut", "swatch": WOOD["color"][:3],
         "rules": [rule(["cabinet_1_wood", "cabinet_1_dark"], WOOD)]},
        {"id": "aluminium", "label": "Aluminium", "swatch": ALUMINIUM["color"][:3],
         "rules": [rule(["cabinet_1_wood", "cabinet_1_dark"], ALUMINIUM)]},
        {"id": "enamel_red", "label": "Red", "swatch": RED_ENAMEL["color"][:3],
         "rules": [rule(["cabinet_1_wood", "cabinet_1_dark"], RED_ENAMEL)]},
    ],
    "fence": [
        {"id": "as_built", "label": "Orange", "swatch": [0.86, 0.36, 0.09]},
        {"id": "galvanised", "label": "Steel", "swatch": GALVANISED["color"][:3],
         "rules": [rule(["fence_"], GALVANISED)]},
        {"id": "forest", "label": "Green", "swatch": FOREST["color"][:3],
         "rules": [rule(["fence_"], FOREST)]},
        {"id": "signal_red", "label": "Red", "swatch": SIGNAL_RED["color"][:3],
         "rules": [rule(["fence_"], SIGNAL_RED)]},
    ],
    "ferris_wheel": [
        {"id": "as_built", "label": "Red", "swatch": [0.78, 0.20, 0.16]},
        {"id": "teal", "label": "Teal", "swatch": TEAL["color"][:3],
         "rules": [rule(["cabin_trim_", "cabin_body_"], TEAL)]},
        {"id": "aluminium", "label": "Aluminium", "swatch": ALUMINIUM["color"][:3],
         "rules": [rule(["cabin_trim_", "cabin_body_"], ALUMINIUM)]},
        {"id": "warm_white", "label": "White", "swatch": WARM_WHITE["color"][:3],
         "rules": [rule(["cabin_trim_", "cabin_body_"], WARM_WHITE)]},
    ],
    "playground_chair_swing_carousel": [
        {"id": "as_built", "label": "Teal", "swatch": [0.10, 0.42, 0.44]},
        {"id": "red_enamel", "label": "Red", "swatch": RED_ENAMEL["color"][:3],
         "rules": [rule(["seat_seat", "seat_accent"], RED_ENAMEL)]},
        {"id": "warm_white", "label": "White", "swatch": WARM_WHITE["color"][:3],
         "rules": [rule(["seat_seat", "seat_accent"], WARM_WHITE)]},
        {"id": "aluminium", "label": "Aluminium", "swatch": ALUMINIUM["color"][:3],
         "rules": [rule(["seat_seat", "seat_accent", "seat_metal"], ALUMINIUM)]},
    ],
    "table_football": [
        {"id": "as_built", "label": "Wood", "swatch": [0.67, 0.50, 0.31]},
        {"id": "walnut", "label": "Walnut", "swatch": WOOD["color"][:3],
         "rules": [rule(["foosball_cabinet_", "foosball_rim_", "foosball_leg_"], WOOD)]},
        {"id": "gloss_black", "label": "Black", "swatch": GLOSS_BLACK["color"][:3],
         "rules": [rule(["foosball_cabinet_", "foosball_rim_", "foosball_leg_"], GLOSS_BLACK)]},
        {"id": "warm_white", "label": "White", "swatch": WARM_WHITE["color"][:3],
         "rules": [rule(["foosball_cabinet_", "foosball_rim_", "foosball_leg_"], WARM_WHITE)]},
    ],
}

# ---------------------------------------------------------------------------
# Real source fragments. Every range is an inclusive line window in the pinned
# commit; markers are substrings used to find the line(s) to highlight.
# ---------------------------------------------------------------------------

SOURCES = {
    "cabinet": {
        "file": "cabinet_doors.py",
        "axes": {
            "component": {
                "ranges": [[1153, 1159], [1162, 1170]],
                "markers": {
                    "flush_slab": '"flush_slab": _door_kind_flush_slab_build',
                    "raised_panel": '"raised_panel": _door_kind_raised_panel_build',
                    "framed_cane": '"framed_cane": _door_kind_framed_cane_build',
                    "glazed_curtain": '"glazed_curtain": _door_kind_glazed_curtain_build',
                },
            },
            "count": {
                "ranges": [[419, 426], [493, 500]],
                "markers_all": ["rows = _row_layout(door_count"],
            },
            "size": {
                "ranges": [[428, 446]],
                "markers_all": ['width = _clamp(_pick(config.carcass_width_m, 0.98), 0.66, 1.50)'],
            },
        },
    },
    "fence": {
        "file": "Fence_Cascade_fences_MORE_THAN_1.py",
        "axes": {
            "component": {
                "ranges": [[660, 684]],
                "markers": {
                    "picket_tubular": 'r.panel_style == "picket_tubular"',
                    "mesh_infill": 'r.panel_style == "mesh_infill"',
                    "solid_half_panel": "else:  # solid_half_panel",
                },
            },
            "count": {
                "ranges": [[305, 312], [725, 731]],
                "markers_all": ["for i in range(1, r.panel_count):"],
            },
            "size": {
                "ranges": [[299, 322]],
                "markers_all": ["len_scale = _clamp(cfg.panel_len_scale, 0.90, 1.12)"],
            },
        },
    },
    "ferris_wheel": {
        "file": "ferris_wheel.py",
        "axes": {
            "component": {
                "ranges": [[1420, 1437]],
                "markers": {
                    "box_cabin": '"box_cabin": add_gondola_box_cabin',
                    "open_basket": '"open_basket": add_gondola_open_basket',
                    "glass_capsule": '"glass_capsule": add_gondola_glass_capsule',
                    "bucket_seat": '"bucket_seat": add_gondola_bucket_seat',
                    "rounded_pod": '"rounded_pod": add_gondola_rounded_pod',
                },
            },
            "count": {
                "ranges": [[1804, 1826]],
                "markers_all": ["for i in range(resolved.num_gondolas):"],
            },
            "size": {
                "ranges": [[484, 506]],
                "markers_all": ["rim_radius = max(config.rim_radius, required_radius)"],
            },
        },
    },
    "carousel": {
        "file": "Playground_playground_chair_swing_carousel.py",
        "axes": {
            "component": {
                "ranges": [[896, 907], [943, 950], [1029, 1036]],
                "markers": {
                    "flat_platform_seat": 'if module == "flat_platform_seat"',
                    "slatted_bucket_rail": 'elif module == "slatted_bucket_rail"',
                    "deep_bucket_seat": "else:  # deep_bucket_seat",
                },
            },
            "count": {
                "ranges": [[251, 267], [601, 604]],
                "markers_all": ["angles = _seat_angles(r.seat_count)"],
            },
            "size": {
                "ranges": [[251, 274]],
                "markers_all": ["rad_scale = _clamp(config.seat_radius_scale, 0.85, 1.20)"],
            },
        },
    },
    "table_football": {
        "file": "Sports_Table_football.py",
        "axes": {
            "component": {
                "ranges": [[1033, 1040], [1042, 1049]],
                "markers": {
                    "tubular_legs_4": 'r.leg_form == "tubular_legs_4"',
                    "splayed_legs_4": 'r.leg_form == "splayed_legs_4"',
                    "side_panels_full_height": "side_panels_full_height:",
                    "cross_x_trestles": 'r.leg_form == "cross_x_trestles"',
                },
            },
            "count": {
                "ranges": [[1042, 1060]],
                "markers_all": ["for rod_spec in r.rods:"],
            },
            "size": {
                "ranges": [[448, 472]],
                "markers_all": ["len_scale = _clamp(cfg.cabinet_length_scale, 0.92, 1.10)"],
            },
        },
    },
}


def combo_key(levels) -> str:
    return "c{}-{}-{}".format(*levels)


def compress_one(src: Path, dst: Path, force: bool) -> tuple[str, int]:
    if dst.exists() and not force and dst.stat().st_mtime >= src.stat().st_mtime:
        return "skip", dst.stat().st_size
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(GLTF_TRANSFORM), "optimize", str(src), str(dst),
        "--compress", "meshopt",
        "--texture-compress", "webp", "--texture-size", "1024",
        "--no-flatten", "--no-join", "--no-palette",
        "--no-instance", "--no-simplify",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"gltf-transform failed on {src}:\n{result.stderr[-1200:]}")
    return "ok", dst.stat().st_size


def python_code(axis: dict, value) -> str:
    field = axis["field"]
    if isinstance(value, str):
        return f'{field} = "{value}"'
    if isinstance(value, float):
        return f"{field} = {value:.2f}".rstrip("0").rstrip(".")
    return f"{field} = {value}"


def load_source_lines(source_root: Path, code_key: str) -> tuple[str, list[str]]:
    spec = SOURCES[code_key]
    path = source_root / spec["file"]
    if not path.exists():
        raise FileNotFoundError(f"source file missing: {path}")
    return spec["file"], path.read_text().splitlines()


def snippet_for(axis_kind: str, code_key: str, source_root: Path,
                level_id: str, cache: dict) -> dict:
    spec = SOURCES[code_key]["axes"][axis_kind]
    if code_key not in cache:
        cache[code_key] = load_source_lines(source_root, code_key)
    filename, lines = cache[code_key]

    rows = []
    highlight: list[int] = []
    for r_index, (a, b) in enumerate(spec["ranges"]):
        if r_index:
            rows.append({"n": None, "t": "⋯"})
        for number in range(a, b + 1):
            if not 1 <= number <= len(lines):
                raise IndexError(f"{filename}: range line {number} out of bounds")
            text = lines[number - 1]
            rows.append({"n": number, "t": text})
            for marker in spec.get("markers_all", []):
                if marker in text:
                    highlight.append(number)
            marker = spec.get("markers", {}).get(level_id)
            if marker and marker in text:
                highlight.append(number)

    if not highlight:
        raise RuntimeError(f"{filename}: no highlight matched level {level_id!r} ({axis_kind})")
    highlight = sorted(set(highlight))
    start = spec["ranges"][0][0]
    end = spec["ranges"][-1][1]
    return {
        "start": start,
        "end": end,
        "url": f"{GH_BASE}{filename}#L{start}-L{end}",
        "lines": rows,
        "highlight": highlight,
    }


def find_default(axis: dict, base_config: dict) -> int:
    value = base_config.get(axis["field"])
    for i, (level_value, _label) in enumerate(axis["levels"]):
        if value == level_value:
            return i
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        numeric = [(abs(value - lv), i) for i, (lv, _l) in enumerate(axis["levels"])
                   if isinstance(lv, (int, float))]
        if numeric:
            return min(numeric)[1]
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--grid-root", default="/tmp/rfw-editing-grid")
    parser.add_argument("--generators-root", default="/tmp/rfw_art")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--force", action="store_true", help="recompress even when up to date")
    parser.add_argument("--out", default=str(PUBLIC))
    args = parser.parse_args()

    grid_root = Path(args.grid_root).expanduser()
    gen_root = Path(args.generators_root).expanduser()
    out_public = Path(args.out).expanduser()
    source_root = gen_root / "specific_editing" / "generators" / "source"
    model_root = out_public / "models" / "editing-grid"
    data_root = out_public / "data"

    report_path = grid_root / "build-report.json"
    if not report_path.exists():
        print(f"missing build report: {report_path}")
        return 2

    # ---- compress the 304 geometry GLBs ----------------------------------
    jobs = []
    for object_id in OBJECT_ORDER:
        showcase = SHOWCASES[object_id]
        for levels in _product_levels(showcase):
            src = grid_root / object_id / combo_key(levels) / "scene.glb"
            if not src.exists():
                print(f"missing geometry: {src}")
                return 2
            dst = model_root / object_id / f"{combo_key(levels)}.glb"
            jobs.append((str(object_id), combo_key(levels), src, dst))

    started = time.perf_counter()
    sizes = {}
    failures = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(compress_one, src, dst, args.force): (obj, key, dst)
                   for obj, key, src, dst in jobs}
        for i, future in enumerate(as_completed(futures), 1):
            obj, key, dst = futures[future]
            try:
                _status, size = future.result()
                sizes[(obj, key)] = size
            except Exception as exc:  # noqa: BLE001
                failures.append(f"{obj}/{key}: {exc}")
            if i % 40 == 0 or i == len(jobs):
                print(f"  compress {i}/{len(jobs)}  {time.perf_counter() - started:.0f}s", flush=True)

    if failures:
        print("compression failures:")
        for line in failures:
            print(" ", line)
        return 1

    # ---- frames: union the four size variants per (component, count) ------
    bounds_jobs = {}
    for object_id in OBJECT_ORDER:
        showcase = SHOWCASES[object_id]
        comp_levels = range(len(showcase["axes"][0]["levels"]))
        count_levels = range(len(showcase["axes"][1]["levels"]))
        size_levels = range(len(showcase["axes"][2]["levels"]))
        for c in comp_levels:
            for n in count_levels:
                paths = [str(grid_root / object_id / combo_key((c, n, s)) / "scene.glb")
                         for s in size_levels]
                bounds_jobs[f"{object_id}|c{c}-{n}"] = paths

    with tempfile.TemporaryDirectory() as tmp:
        jobs_path = Path(tmp) / "bounds-jobs.json"
        out_path = Path(tmp) / "bounds.json"
        jobs_path.write_text(json.dumps(bounds_jobs))
        result = subprocess.run(
            ["node", str(ROOT / "scripts" / "editing_bounds.mjs"), str(jobs_path), str(out_path)],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            print(result.stdout)
            print(result.stderr)
            return 1
        frames = json.loads(out_path.read_text())["frames"]
    print(f"  frames {len(frames)}")

    # ---- assemble data -----------------------------------------------------
    report = json.loads(report_path.read_text())
    by_key = {(r["object"], r["key"]): r for r in report["records"] if r["status"] == "ok"}

    objects = []
    cache: dict = {}
    for object_id in OBJECT_ORDER:
        showcase = SHOWCASES[object_id]
        meta = META[object_id]
        code_key = showcase["code_key"]
        spec = json.loads(
            (gen_root / "specific_editing" / "specs" / "single_variable" / showcase["spec"]).read_text()
        )
        base_config = spec.get("base_config", {})

        axes = []
        for axis in showcase["axes"]:
            levels = []
            for level_value, label in axis["levels"]:
                level_id = str(level_value)
                levels.append({
                    "id": level_id,
                    "label": label,
                    "value": level_value,
                    "code": python_code(axis, level_value),
                })
            axes.append({
                "kind": axis["kind"],
                "field": axis["field"],
                "label": axis["label"],
                "unit": axis.get("unit"),
                "levels": levels,
                "default": find_default(axis, base_config),
            })

        geometry = {}
        triangles = 0
        for c in range(len(showcase["axes"][0]["levels"])):
            for n in range(len(showcase["axes"][1]["levels"])):
                for s in range(len(showcase["axes"][2]["levels"])):
                    key = combo_key((c, n, s))
                    record = by_key.get((object_id, key))
                    geometry[key] = {
                        "url": f"models/editing-grid/{object_id}/{key}.glb",
                        "bytes": sizes[(object_id, key)],
                        "triangles": record.get("triangle_count") if record else None,
                    }
                    triangles += (record or {}).get("triangle_count") or 0

        model_frames = {
            key.split("|", 1)[1]: frame
            for key, frame in frames.items()
            if key.startswith(f"{object_id}|")
        }

        sources = {}
        for axis in showcase["axes"]:
            kind = axis["kind"]
            sources[kind] = {
                "file": SOURCES[code_key]["file"],
                "path": f"specific_editing/generators/source/{SOURCES[code_key]['file']}",
                "commit": COMMIT,
                "levels": [
                    snippet_for(kind, code_key, source_root, str(level_value), cache)
                    for level_value, _label in axis["levels"]
                ],
            }

        objects.append({
            "id": object_id,
            "name": meta["name"],
            "tagline": meta["tagline"],
            "kindNoun": meta["kind_noun"],
            "generator": showcase["generator"],
            "codeKey": code_key,
            "thumbnail": f"media/editing/{object_id}.webp",
            "axes": axes,
            "materials": MATERIALS[object_id],
            "geometry": geometry,
            "frames": model_frames,
            "sources": sources,
            "counts": {
                "glb": len(geometry),
                "triangles": triangles,
                "bytes": sum(g["bytes"] for g in geometry.values()),
            },
        })

    data = {
        "version": 2,
        "commit": COMMIT,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "engine": "precompiled generator runs · meshopt + webp",
        "totals": {
            "objects": len(objects),
            "glb": sum(o["counts"]["glb"] for o in objects),
            "triangles": sum(o["counts"]["triangles"] for o in objects),
            "bytes": sum(o["counts"]["bytes"] for o in objects),
        },
        "objects": objects,
    }
    data_root.mkdir(parents=True, exist_ok=True)
    (data_root / "editing.json").write_text(json.dumps(data, indent=1) + "\n")

    total = sum(sizes.values())
    print(f"geometry GLBs: {len(sizes)}")
    print(f"compressed bytes: {total / 1e6:.1f} MB")
    print(f"data: {data_root / 'editing.json'} ({len((data_root / 'editing.json').read_text()) / 1e3:.0f} KB)")
    return 0


def _product_levels(showcase):
    import itertools
    return itertools.product(*[range(len(a["levels"])) for a in showcase["axes"]])


if __name__ == "__main__":
    sys.exit(main())

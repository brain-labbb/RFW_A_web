#!/usr/bin/env python3
"""Precompile every component/count/size combination of the editing showcases.

The paper gallery behaves like the CAS web edit: each object exposes a small
number of levels per axis, and *every* Cartesian combination is a real run of
the same generator, baked to its own GLB.  The browser only picks a file, it
never builds geometry.

Run from the web repo root:

    python3 scripts/build_editing_grid.py --generators-root /path/to/RoboFlywheel-Articulation

Outputs (default `/tmp/rfw-editing-grid`):

    <object>/c<c>-<n>-<s>/scene.glb     uncompressed Z-up scene
    <object>/c<c>-<n>-<s>/meta.json     requested config, part names, timing
    build-report.json                   per-combo status, failures, totals
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from editing_grid import OBJECT_ORDER, SHOWCASES  # noqa: E402

STATE: dict = {}


def _boot(generators_root: str, spec_root: str, out_root: str) -> None:
    sys.path.insert(0, generators_root)
    from sdk import AssetContext  # noqa: F401
    from specific_editing.export import export_scene_glb  # noqa: F401
    from specific_editing.generators import get_generator  # noqa: F401

    STATE["AssetContext"] = AssetContext
    STATE["export_scene_glb"] = export_scene_glb
    STATE["get_generator"] = get_generator
    STATE["spec_root"] = Path(spec_root)
    STATE["out_root"] = Path(out_root)


def combo_key(levels: tuple[int, int, int]) -> str:
    return "c{}-{}-{}".format(*levels)


def build_one(job: tuple[str, tuple[int, int, int]]) -> dict:
    object_id, levels = job
    showcase = SHOWCASES[object_id]
    out_root: Path = STATE["out_root"]
    out_dir = out_root / object_id / combo_key(levels)
    started = time.perf_counter()
    record: dict = {"object": object_id, "levels": list(levels), "key": combo_key(levels)}
    try:
        spec = json.loads((STATE["spec_root"] / showcase["spec"]).read_text())
        overrides = {axis["field"]: axis["levels"][level][0]
                     for axis, level in zip(showcase["axes"], levels)}
        config_values = {**spec["base_config"], **overrides}
        registration = STATE["get_generator"](showcase["generator"])
        config = registration.make_config(config_values, seed=spec.get("seed"))
        resolved = registration.resolve(config)
        resolved_json = {
            field: getattr(resolved, field)
            for field in getattr(resolved, "__dataclass_fields__", {})
        }
        out_dir.mkdir(parents=True, exist_ok=True)
        model = registration.build(config, assets=STATE["AssetContext"](out_dir))
        parts = [part.name for part in model.parts]
        receipt = STATE["export_scene_glb"](model, out_dir / "scene.glb")
        record.update(
            status="ok",
            requested=overrides,
            resolved={k: v for k, v in resolved_json.items() if isinstance(v, (int, float, str, bool))},
            parts=parts,
            surface_count=receipt["surface_count"],
            triangle_count=receipt["triangle_count"],
            bytes=receipt["bytes"],
            seconds=round(time.perf_counter() - started, 2),
        )
    except Exception as exc:  # noqa: BLE001 - every failure is reported, never raised
        record.update(
            status="error",
            error=f"{type(exc).__name__}: {exc}",
            traceback=traceback.format_exc(limit=4),
            seconds=round(time.perf_counter() - started, 2),
        )
    (out_dir / "meta.json").parent.mkdir(parents=True, exist_ok=True)
    (out_dir / "meta.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def build_reference(object_id: str) -> dict:
    """Build the spec's untouched base configuration as a fixed reference GLB."""
    showcase = SHOWCASES[object_id]
    out_root: Path = STATE["out_root"]
    out_dir = out_root / object_id / "reference"
    started = time.perf_counter()
    record: dict = {"object": object_id, "levels": [], "key": "reference"}
    try:
        spec = json.loads((STATE["spec_root"] / showcase["spec"]).read_text())
        registration = STATE["get_generator"](showcase["generator"])
        config = registration.make_config(spec["base_config"], seed=spec.get("seed"))
        resolved = registration.resolve(config)
        resolved_json = {
            field: getattr(resolved, field)
            for field in getattr(resolved, "__dataclass_fields__", {})
        }
        out_dir.mkdir(parents=True, exist_ok=True)
        model = registration.build(config, assets=STATE["AssetContext"](out_dir))
        parts = [part.name for part in model.parts]
        receipt = STATE["export_scene_glb"](model, out_dir / "scene.glb")
        record.update(
            status="ok",
            requested=dict(spec["base_config"]),
            resolved={k: v for k, v in resolved_json.items() if isinstance(v, (int, float, str, bool))},
            parts=parts,
            surface_count=receipt["surface_count"],
            triangle_count=receipt["triangle_count"],
            bytes=receipt["bytes"],
            seconds=round(time.perf_counter() - started, 2),
        )
    except Exception as exc:  # noqa: BLE001
        record.update(
            status="error",
            error=f"{type(exc).__name__}: {exc}",
            traceback=traceback.format_exc(limit=4),
            seconds=round(time.perf_counter() - started, 2),
        )
    (out_dir / "meta.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--generators-root", default=os.environ.get("RFW_ART_ROOT", ""))
    parser.add_argument("--out", default="/tmp/rfw-editing-grid")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--objects", default=",".join(OBJECT_ORDER))
    parser.add_argument("--limit", type=int, default=0, help="smoke-test: build only N combos")
    parser.add_argument("--references-only", action="store_true",
                        help="build one untouched base-config GLB per object")
    args = parser.parse_args()

    root = Path(args.generators_root).expanduser()
    if not (root / "specific_editing" / "generators").is_dir():
        print(f"--generators-root does not look like the RFW-A generator repo: {root}")
        return 2
    spec_root = root / "specific_editing" / "specs" / "single_variable"
    out_root = Path(args.out).expanduser()

    wanted = [o for o in args.objects.split(",") if o]
    if args.references_only:
        print(f"building {len(wanted)} reference configurations -> {out_root}", flush=True)
        with ProcessPoolExecutor(
            max_workers=min(len(wanted), args.workers),
            initializer=_boot,
            initargs=(str(root), str(spec_root), str(out_root)),
        ) as pool:
            records = list(pool.map(build_reference, wanted))
        for record in records:
            print(f"  {record['object']}: {record['status']} {record.get('bytes', 0) / 1e3:.0f} KB",
                  flush=True)
            if record["status"] != "ok":
                print(f"    {record.get('error')}")
        return 0 if all(r["status"] == "ok" for r in records) else 1

    jobs = [
        (object_id, levels)
        for object_id in wanted
        for levels in itertools.product(*[range(len(a["levels"])) for a in SHOWCASES[object_id]["axes"]])
    ]
    if args.limit:
        jobs = jobs[: args.limit]
    print(f"building {len(jobs)} combinations -> {out_root}", flush=True)

    records: list[dict] = []
    started = time.perf_counter()
    with ProcessPoolExecutor(
        max_workers=args.workers,
        initializer=_boot,
        initargs=(str(root), str(spec_root), str(out_root)),
    ) as pool:
        futures = {pool.submit(build_one, job): job for job in jobs}
        for i, future in enumerate(as_completed(futures), 1):
            record = future.result()
            records.append(record)
            if record["status"] != "ok":
                print(f"  FAIL {record['object']} {record['key']}: {record['error']}", flush=True)
            elif i % 10 == 0 or i == len(jobs):
                done = time.perf_counter() - started
                print(f"  {i}/{len(jobs)}  {done:6.1f}s", flush=True)

    records.sort(key=lambda r: (OBJECT_ORDER.index(r["object"]), r["levels"]))
    ok = [r for r in records if r["status"] == "ok"]
    report = {
        "combinations": len(records),
        "ok": len(ok),
        "failed": len(records) - len(ok),
        "seconds": round(time.perf_counter() - started, 1),
        "raw_bytes": sum(r.get("bytes", 0) for r in ok),
        "records": records,
    }
    out_root.mkdir(parents=True, exist_ok=True)
    (out_root / "build-report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(f"ok {report['ok']}/{report['combinations']} in {report['seconds']}s, "
          f"raw {report['raw_bytes']/1e6:.1f} MB")
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

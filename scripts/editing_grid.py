#!/usr/bin/env python3
"""Declarative definition of the directed-editing showcase grid.

One entry per showcase object: the generator id, the source spec used for the
base configuration, and the levels exposed for component / count / size.
Count and size each expose four levels; component keeps the values that the
generator already ships publicly.
"""

from __future__ import annotations

SHOWCASES = {
    "cabinet_paper_showcase": {
        "generator": "cabinet",
        "spec": "cabinet_paper_showcase.json",
        "code_key": "cabinet",
        "axes": [
            {
                "kind": "component",
                "field": "door_kind",
                "label": "Door module",
                "levels": [
                    ("flush_slab", "flush slab"),
                    ("raised_panel", "raised panel"),
                    ("framed_cane", "framed cane"),
                    ("glazed_curtain", "glazed curtain"),
                ],
            },
            {
                "kind": "count",
                "field": "door_count",
                "label": "Door count",
                "levels": [(1, "1"), (2, "2"), (3, "3"), (4, "4")],
                "unit": "doors",
            },
            {
                "kind": "size",
                "field": "carcass_width_m",
                "label": "Carcass width",
                "levels": [
                    (0.78, "0.78 m"),
                    (1.0, "1.00 m"),
                    (1.26, "1.26 m"),
                    (1.5, "1.50 m"),
                ],
            },
        ],
    },
    "fence": {
        "generator": "fence",
        "spec": "fence.json",
        "code_key": "fence",
        "axes": [
            {
                "kind": "component",
                "field": "panel_style",
                "label": "Panel infill",
                "levels": [
                    ("picket_tubular", "picket tubular"),
                    ("mesh_infill", "mesh infill"),
                    ("solid_half_panel", "solid half panel"),
                ],
            },
            {
                "kind": "count",
                "field": "panel_count",
                "label": "Panel count",
                "levels": [(2, "2"), (3, "3"), (4, "4"), (10, "10")],
                "unit": "panels",
            },
            {
                "kind": "size",
                "field": "panel_len_scale",
                "label": "Panel length",
                "levels": [(0.90, "0.90×"), (0.95, "0.95×"), (1.06, "1.06×"), (1.12, "1.12×")],
            },
        ],
    },
    "ferris_wheel": {
        "generator": "ferris_wheel",
        "spec": "ferris_wheel.json",
        "code_key": "ferris_wheel",
        "axes": [
            {
                "kind": "component",
                "field": "gondola_style",
                "label": "Gondola module",
                "levels": [
                    ("box_cabin", "box cabin"),
                    ("open_basket", "open basket"),
                    ("glass_capsule", "glass capsule"),
                    ("bucket_seat", "bucket seat"),
                    ("rounded_pod", "rounded pod"),
                ],
            },
            {
                "kind": "count",
                "field": "num_gondolas",
                "label": "Gondola count",
                "levels": [(8, "8"), (12, "12"), (16, "16"), (20, "20")],
                "unit": "gondolas",
            },
            {
                "kind": "size",
                "field": "rim_radius",
                "label": "Wheel radius",
                "levels": [(0.70, "0.70 m"), (0.98, "0.98 m"), (1.12, "1.12 m"), (1.28, "1.28 m")],
            },
        ],
    },
    "playground_chair_swing_carousel": {
        "generator": "playground_chair_swing_carousel",
        "spec": "playground_chair_swing_carousel.json",
        "code_key": "carousel",
        "axes": [
            {
                "kind": "component",
                "field": "seat_type_module",
                "label": "Chair module",
                "levels": [
                    ("flat_platform_seat", "flat platform seat"),
                    ("slatted_bucket_rail", "slatted bucket rail"),
                    ("deep_bucket_seat", "deep bucket seat"),
                ],
            },
            {
                "kind": "count",
                "field": "seat_count",
                "label": "Chair count",
                "levels": [(2, "2"), (4, "4"), (6, "6"), (8, "8")],
                "unit": "chairs",
            },
            {
                "kind": "size",
                "field": "seat_radius_scale",
                "label": "Ring radius",
                "levels": [(0.85, "0.85×"), (1.0, "1.00×"), (1.10, "1.10×"), (1.20, "1.20×")],
            },
        ],
    },
    "table_football": {
        "generator": "table_football",
        "spec": "table_football.json",
        "code_key": "table_football",
        "axes": [
            {
                "kind": "component",
                "field": "leg_form",
                "label": "Support module",
                "levels": [
                    ("tubular_legs_4", "tubular legs"),
                    ("splayed_legs_4", "splayed legs"),
                    ("side_panels_full_height", "full-height panels"),
                    ("cross_x_trestles", "cross-x trestles"),
                ],
            },
            {
                "kind": "count",
                "field": "rod_count",
                "label": "Player rods",
                "levels": [(6, "6"), (8, "8"), (10, "10"), (12, "12")],
                "unit": "rods",
            },
            {
                "kind": "size",
                "field": "cabinet_length_scale",
                "label": "Cabinet length",
                "levels": [(0.92, "0.92×"), (1.0, "1.00×"), (1.05, "1.05×"), (1.10, "1.10×")],
            },
        ],
    },
}

OBJECT_ORDER = list(SHOWCASES)

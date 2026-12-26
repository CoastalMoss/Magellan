from __future__ import annotations

from pathlib import Path
from typing import Any

from helpers import load_sample_json

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]

ALL_SHAPES = (
    "rounded",
    "rect",
    "circle",
    "diamond",
    "hexagon",
    "pentagon",
    "cylinder",
    "sticky",
    "text",
)
ALL_PLANES = ("xy", "xz", "yz")
ALL_CONNECTOR_STYLES = ("solid", "dashed", "dotted")
ALL_ROUTINGS = ("orthogonal", "straight")
ALL_ARROWS = ("end", "both", "none")


def make_box(
    box_id: str,
    text: str = "Box",
    x: float = 0.0,
    y: float = 0.0,
    z: float = 0.0,
    width: float = 160.0,
    height: float = 72.0,
    depth: float = 16.0,
    shape: str = "rounded",
    fill_color: str = "#ffffff",
    border_color: str = "#334155",
    text_color: str = "#0f172a",
    font_size: int = 14,
) -> dict[str, Any]:
    return {
        "id": box_id,
        "text": text,
        "x": x,
        "y": y,
        "z": z,
        "width": width,
        "height": height,
        "depth": depth,
        "shape": shape,
        "fillColor": fill_color,
        "borderColor": border_color,
        "textColor": text_color,
        "fontSize": font_size,
    }


def make_connector(
    conn_id: str,
    source_id: str,
    target_id: str,
    label: str = "",
    style: str = "solid",
    routing: str = "orthogonal",
    arrow: str = "end",
    color: str = "#475569",
) -> dict[str, Any]:
    return {
        "id": conn_id,
        "sourceId": source_id,
        "targetId": target_id,
        "label": label,
        "style": style,
        "routing": routing,
        "arrow": arrow,
        "color": color,
    }


def make_doc(
    boxes: list[dict[str, Any]] | None = None,
    connectors: list[dict[str, Any]] | None = None,
    mode: str = "2d",
    active_plane: str = "xy",
    plane_offset: float = 0.0,
) -> dict[str, Any]:
    return {
        "version": 1,
        "mode": mode,
        "activePlane": active_plane,
        "planeOffset": plane_offset,
        "boxes": {b["id"]: b for b in (boxes or [])},
        "connectors": {c["id"]: c for c in (connectors or [])},
    }


def pair_doc(
    *,
    ax: float = 0.0,
    ay: float = 0.0,
    az: float = 0.0,
    bx: float = 240.0,
    by: float = 0.0,
    bz: float = 150.0,
    w: float = 160.0,
    h: float = 72.0,
    mode: str = "3d",
    plane: str = "xy",
    connected: bool = False,
) -> dict[str, Any]:
    a = make_box("box-a", text="Box A", x=ax, y=ay, z=az, width=w, height=h)
    b = make_box("box-b", text="Box B", x=bx, y=by, z=bz, width=w, height=h)
    conns = [make_connector("conn-ab", "box-a", "box-b")] if connected else []
    return make_doc([a, b], conns, mode=mode, active_plane=plane)


def multi_pair_colliding_doc() -> dict[str, Any]:
    """Three boxes all mutually overlapping in XY while separated in Z."""
    a = make_box("box-a", text="Alpha", x=0.0, y=0.0, z=0.0, width=160, height=80)
    b = make_box("box-b", text="Beta", x=60.0, y=20.0, z=120.0, width=160, height=80)
    c = make_box("box-c", text="Gamma", x=30.0, y=-20.0, z=240.0, width=160, height=80)
    return make_doc([a, b, c], [], mode="3d", active_plane="xy")


def two_pair_colliding_doc() -> dict[str, Any]:
    """Six-node 3D map containing two distinct colliding pairs: (A, B) and (C, D)."""
    boxes = [
        make_box("box-a", text="Node A", x=-200.0, y=100.0, z=0.0, width=160, height=72),
        make_box("box-b", text="Node B", x=-140.0, y=110.0, z=140.0, width=160, height=72),
        make_box("box-c", text="Node C", x=220.0, y=-100.0, z=0.0, width=160, height=72),
        make_box("box-d", text="Node D", x=280.0, y=-110.0, z=160.0, width=160, height=72),
        make_box("box-e", text="Node E", x=0.0, y=260.0, z=80.0, width=160, height=72),
        make_box("box-f", text="Node F", x=0.0, y=-260.0, z=200.0, width=160, height=72),
    ]
    conns = [
        make_connector("c-ae", "box-a", "box-e"),
        make_connector("c-ec", "box-e", "box-c"),
        make_connector("c-df", "box-d", "box-f"),
    ]
    return make_doc(boxes, conns, mode="3d", active_plane="xy")


def multi_layer_arch_doc() -> dict[str, Any]:
    """4-layer architecture stack colliding on XY (identical X, overlapping Y) yet disjoint on XZ (Z step=140 > H=72)."""
    boxes = [
        make_box("client", text="Web Client", x=0.0, y=0.0, z=0.0, width=180, height=72, shape="rounded"),
        make_box("gateway", text="API Gateway", x=20.0, y=20.0, z=140.0, width=180, height=72, shape="hexagon"),
        make_box("auth", text="Auth Service", x=40.0, y=-15.0, z=280.0, width=180, height=72, shape="rect"),
        make_box("db", text="Postgres DB", x=10.0, y=10.0, z=420.0, width=180, height=72, shape="cylinder"),
    ]
    conns = [
        make_connector("c1", "client", "gateway", label="HTTPS"),
        make_connector("c2", "gateway", "auth", label="JWT"),
        make_connector("c3", "auth", "db", label="SQL"),
    ]
    return make_doc(boxes, conns, mode="3d", active_plane="xy")


def malformed_json_payloads() -> list[str]:
    return [
        "{not valid json",
        "",
        "null",
        "[]",
    ]


def invalid_schema_payloads() -> list[dict[str, Any]]:
    return [
        {"version": 99, "mode": "2d", "activePlane": "xy", "planeOffset": 0, "boxes": {}, "connectors": {}},
        {"version": 1, "mode": "2d"},
        make_doc([make_box("b1", "Bad", 0, 0, 0, shape="invalid-shape")], [], mode="2d"),
    ]


# ---------------------------------------------------------------------------
# Faithful Digitized Sample Map JSON v1 Fixtures (Sample maps/*)
# ---------------------------------------------------------------------------


def sample_screenshot_2d() -> dict[str, Any]:
    """Digitized from Sample maps/Screenshot 2026-11-27 192700.png (16 nodes, 20 edges, disjoint 2D)."""
    boxes = [
        make_box("node_bistro", text="bistro\n(normalized\noutput 2.\njsonl)", x=-860, y=10, z=0, width=150, height=110, depth=16, shape="rounded", fill_color="#ffffff", border_color="#15803d", text_color="#1a1a1a", font_size=14),
        make_box("node_btcatex", text="BTCatex", x=-860, y=-170, z=0, width=140, height=84, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1d4ed8", text_color="#1a1a1a", font_size=14),
        make_box("node_problema_e", text='problema di\ntaggatura\ndelle "e"', x=-710, y=175, z=0, width=136, height=92, depth=16, shape="rounded", fill_color="#ffffff", border_color="#b91c1c", text_color="#1a1a1a", font_size=14),
        make_box("node_taggatura_bio", text="taggatura BIO\ndeterministica\ncon CM", x=-610, y=-80, z=0, width=160, height=100, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_split_tvt", text="split\ntrain/val/test", x=-380, y=10, z=0, width=148, height=88, depth=16, shape="rounded", fill_color="#ffffff", border_color="#15803d", text_color="#1a1a1a", font_size=14),
        make_box("node_split_tt", text="split train/test", x=-380, y=-170, z=0, width=148, height=80, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1d4ed8", text_color="#1a1a1a", font_size=14),
        make_box("node_gold_vocab", text="gold vocab", x=-150, y=-80, z=0, width=140, height=84, depth=16, shape="rounded", fill_color="#ffffff", border_color="#b47b00", text_color="#1a1a1a", font_size=14),
        make_box("node_only_training", text="ne uso solo il\ntraining set\nper non far\nbarare il MWU", x=80, y=10, z=0, width=156, height=108, depth=16, shape="rounded", fill_color="#ffffff", border_color="#b47b00", text_color="#1a1a1a", font_size=14),
        make_box("node_use_whole", text="lo uso per\nintero perché\nsono testi\nnuovi", x=80, y=-170, z=0, width=156, height=108, depth=16, shape="rounded", fill_color="#ffffff", border_color="#b47b00", text_color="#1a1a1a", font_size=14),
        make_box("node_training", text="training", x=310, y=-80, z=0, width=112, height=112, depth=16, shape="circle", fill_color="#ffffff", border_color="#7e22ce", text_color="#1a1a1a", font_size=14),
        make_box("node_spanmarker", text="dataset\ntaggato da\nSpanMarker", x=500, y=-80, z=0, width=150, height=96, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_low_confidence", text="può avere senso applicarlo solo su\nprevisioni con confidence score\nbasso?", x=700, y=95, z=0, width=260, height=84, depth=16, shape="rounded", fill_color="#ffffff", border_color="#b91c1c", text_color="#1a1a1a", font_size=13),
        make_box("node_mwu", text="multi word\nupgrader", x=700, y=-80, z=0, width=118, height=118, depth=16, shape="circle", fill_color="#ffffff", border_color="#b91c1c", text_color="#1a1a1a", font_size=14),
        make_box("node_upgraded", text="upgraded\ndataset\n(hybrid)", x=900, y=-80, z=0, width=140, height=96, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_eval_upgrader", text="l'upgrader ha\neffettivamente\nmigliorato i\nmatch? o li ha\ndegradati?", x=900, y=-290, z=0, width=156, height=124, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_idealmente_note", text='idealmente dovrebbe corrispondere al\ndataset di input + alcuni termini "nascosti",\npotenziali candidati da lemmatizzare, non\nelencati in bistro (falsi positivi)', x=40, y=295, z=0, width=420, height=100, depth=8, shape="text", fill_color="transparent", border_color="transparent", text_color="#1a1a1a", font_size=14),
    ]
    conns = [
        make_connector("conn_s1_01", "node_bistro", "node_taggatura_bio", label="", style="solid", routing="orthogonal", arrow="end", color="#15803d"),
        make_connector("conn_s1_02", "node_btcatex", "node_taggatura_bio", label="", style="solid", routing="orthogonal", arrow="end", color="#1d4ed8"),
        make_connector("conn_s1_03", "node_problema_e", "node_taggatura_bio", label="", style="solid", routing="orthogonal", arrow="end", color="#b91c1c"),
        make_connector("conn_s1_04", "node_taggatura_bio", "node_split_tvt", label="", style="solid", routing="orthogonal", arrow="end", color="#15803d"),
        make_connector("conn_s1_05", "node_taggatura_bio", "node_split_tt", label="", style="solid", routing="orthogonal", arrow="end", color="#1d4ed8"),
        make_connector("conn_s1_06", "node_split_tvt", "node_gold_vocab", label="", style="solid", routing="orthogonal", arrow="end", color="#15803d"),
        make_connector("conn_s1_07", "node_split_tt", "node_gold_vocab", label="", style="solid", routing="orthogonal", arrow="end", color="#1d4ed8"),
        make_connector("conn_s1_08", "node_gold_vocab", "node_only_training", label="", style="solid", routing="orthogonal", arrow="end", color="#1d4ed8"),
        make_connector("conn_s1_09", "node_gold_vocab", "node_use_whole", label="", style="solid", routing="orthogonal", arrow="end", color="#1d4ed8"),
        make_connector("conn_s1_10", "node_only_training", "node_training", label="", style="solid", routing="orthogonal", arrow="end", color="#15803d"),
        make_connector("conn_s1_11", "node_use_whole", "node_training", label="", style="solid", routing="orthogonal", arrow="end", color="#15803d"),
        make_connector("conn_s1_12", "node_training", "node_spanmarker", label="", style="solid", routing="straight", arrow="end", color="#1a1a1a"),
        make_connector("conn_s1_13", "node_spanmarker", "node_mwu", label="", style="solid", routing="straight", arrow="end", color="#1a1a1a"),
        make_connector("conn_s1_14", "node_low_confidence", "node_mwu", label="", style="solid", routing="straight", arrow="end", color="#1a1a1a"),
        make_connector("conn_s1_15", "node_mwu", "node_upgraded", label="", style="solid", routing="straight", arrow="end", color="#1a1a1a"),
        make_connector("conn_s1_16", "node_eval_upgrader", "node_upgraded", label="", style="solid", routing="straight", arrow="end", color="#1a1a1a"),
        make_connector("conn_s1_17", "node_upgraded", "node_taggatura_bio", label="", style="dotted", routing="orthogonal", arrow="end", color="#374151"),
        make_connector("conn_s1_18", "node_upgraded", "node_gold_vocab", label="", style="dotted", routing="orthogonal", arrow="end", color="#374151"),
        make_connector("conn_s1_19", "node_btcatex", "node_use_whole", label="", style="dotted", routing="orthogonal", arrow="end", color="#374151"),
        make_connector("conn_s1_20", "node_taggatura_bio", "node_mwu", label="", style="dotted", routing="orthogonal", arrow="end", color="#374151"),
    ]
    return make_doc(boxes, conns, mode="2d", active_plane="xy")


def sample_themis1_2d() -> dict[str, Any]:
    """Digitized from Sample maps/Themis 1.jpg (17 nodes, 20 edges, disjoint vertical flowchart)."""
    boxes = [
        make_box("node_bistro_terms", text="bistro_terms\n.csv", x=110, y=660, z=0, width=136, height=68, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_look_for_label", text="look for bistro and termdat terms in:", x=110, y=575, z=0, width=290, height=36, depth=8, shape="text", fill_color="transparent", border_color="transparent", text_color="#1a1a1a", font_size=13),
        make_box("node_swiltra", text="swiltra\ncorpus (DE-\nch)", x=-220, y=460, z=0, width=168, height=84, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_bistro_btcatex", text="bistro +\nBTCatex\n(DE-it)", x=0, y=460, z=0, width=168, height=84, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_ris_corpus", text="RIS corpus\n(DE-at)", x=220, y=460, z=0, width=168, height=84, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_de_de_corpus", text="DE-de\ncorpus", x=440, y=460, z=0, width=168, height=84, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_term_diamond", text="if term T appears at least\nN times in the corpus,\nadd it to\nmulticentric_termbase\nusing relevant language\nvariety label", x=110, y=240, z=0, width=380, height=220, depth=16, shape="diamond", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=13),
        make_box("node_context_matcher", text="ContextMatcher tags\nthe spans in the four\ncorpora using\nmulticentric_termbase", x=110, y=15, z=0, width=220, height=96, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_nn_input", text="what should the input\nfor the neural network\nlook like?", x=110, y=-140, z=0, width=210, height=88, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#b91c1c", font_size=14),
        make_box("node_spans_annotated", text="spans should be already\nannotated (?)", x=-120, y=-295, z=0, width=210, height=80, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_boolean_matrices", text="if we annotate term\nvariety using boolean\nmatrices, the model", x=-410, y=-295, z=0, width=220, height=92, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_non_terms_masked", text="non-terms (i.e. regular\nwords) should be kept /\nmasked?", x=-120, y=-440, z=0, width=210, height=88, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_no_spans_auto", text="or maybe we don't use\nspans at all and just let\nthe model generalize\nautomatically?", x=340, y=-295, z=0, width=230, height=96, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_our_goal", text="more\nimportantly:\nwhat is our\ngoal?", x=110, y=-585, z=0, width=124, height=124, depth=16, shape="circle", fill_color="#ffffff", border_color="#b91c1c", text_color="#b91c1c", font_size=14),
        make_box("node_classify_terms_variety", text='having the model (multi-)\nclassifying the terms in a text by\nvariety and "manually" inferring\nlanguage variety from\nprediction labels', x=-120, y=-770, z=0, width=260, height=112, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_predict_variety_directly", text="having the model predict\nlanguage variety directly", x=340, y=-770, z=0, width=230, height=96, depth=16, shape="rounded", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
        make_box("node_example_terms", text="e.g.: term A > DE-it,\nDE-at; term B: DE-de\nonly; ...", x=-120, y=-915, z=0, width=220, height=92, depth=16, shape="pentagon", fill_color="#ffffff", border_color="#1a1a1a", text_color="#1a1a1a", font_size=14),
    ]
    conns = [
        make_connector("conn_t1_01", "node_bistro_terms", "node_look_for_label", label="", style="solid", routing="straight", arrow="none", color="#1a1a1a"),
        make_connector("conn_t1_02", "node_look_for_label", "node_swiltra", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_03", "node_look_for_label", "node_bistro_btcatex", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_04", "node_look_for_label", "node_ris_corpus", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_05", "node_look_for_label", "node_de_de_corpus", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_06", "node_swiltra", "node_term_diamond", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_07", "node_bistro_btcatex", "node_term_diamond", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_08", "node_ris_corpus", "node_term_diamond", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_09", "node_de_de_corpus", "node_term_diamond", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_10", "node_term_diamond", "node_context_matcher", label="", style="solid", routing="straight", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_11", "node_context_matcher", "node_nn_input", label="", style="solid", routing="straight", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_12", "node_nn_input", "node_spans_annotated", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_13", "node_nn_input", "node_no_spans_auto", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_14", "node_nn_input", "node_our_goal", label="", style="solid", routing="straight", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_15", "node_spans_annotated", "node_boolean_matrices", label="", style="solid", routing="straight", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_16", "node_spans_annotated", "node_non_terms_masked", label="", style="solid", routing="straight", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_17", "node_our_goal", "node_classify_terms_variety", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_18", "node_our_goal", "node_predict_variety_directly", label="", style="solid", routing="orthogonal", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_19", "node_classify_terms_variety", "node_example_terms", label="", style="solid", routing="straight", arrow="end", color="#1a1a1a"),
        make_connector("conn_t1_20", "node_predict_variety_directly", "node_no_spans_auto", label="", style="solid", routing="orthogonal", arrow="end", color="#9ca3af"),
    ]
    return make_doc(boxes, conns, mode="2d", active_plane="xy")


def sample_themis1_3d_noncolliding() -> dict[str, Any]:
    """Multi-layer 3D non-colliding variant of Themis 1 matching samples/themis-1-3d-noncolliding.json."""
    doc = sample_themis1_2d()
    doc["mode"] = "3d"
    z_layers = {
        "node_bistro_terms": -150,
        "node_look_for_label": -120,
        "node_swiltra": -80,
        "node_bistro_btcatex": -40,
        "node_ris_corpus": -40,
        "node_de_de_corpus": -80,
        "node_term_diamond": 0,
        "node_context_matcher": 60,
        "node_nn_input": 100,
        "node_spans_annotated": 140,
        "node_boolean_matrices": 160,
        "node_non_terms_masked": 140,
        "node_no_spans_auto": 180,
        "node_our_goal": 220,
        "node_classify_terms_variety": 260,
        "node_predict_variety_directly": 180,
        "node_example_terms": 300,
    }
    for bid, z_val in z_layers.items():
        doc["boxes"][bid]["z"] = z_val
    return doc


def sample_themis2_2d_noncolliding() -> dict[str, Any]:
    """Non-colliding 2D baseline of Sample maps/Themis 2.jpg (sticky note placed cleanly to the left of Sentence ID)."""
    boxes = [
        make_box("t2-q1", text="Which of these sentences are already in BTCatex (unpaired)?", x=-200, y=420, z=0, width=280, height=96, shape="pentagon", fill_color="#d96b6b", border_color="#991b1b"),
        make_box("t2-it", text="Italian sentences", x=-310, y=240, z=0, width=150, height=96, shape="rounded", border_color="#1d4ed8"),
        make_box("t2-de", text="German sentences", x=-90, y=240, z=0, width=150, height=96, shape="rounded", border_color="#d97706"),
        make_box("t2-strat", text="Possible alignment strategies:", x=-200, y=80, z=0, width=220, height=76, shape="pentagon"),
        make_box("t2-sticky", text="Check matching algorithm!", x=-620, y=-40, z=0, width=96, height=96, shape="sticky", fill_color="#fef08a", border_color="#eab308"),
        make_box("t2-sid", text="Sentence ID", x=-430, y=-100, z=0, width=140, height=140, shape="circle"),
        make_box("t2-align", text="Align files", x=-250, y=-100, z=0, width=140, height=140, shape="circle"),
        make_box("t2-lineno", text="Line number (?)", x=-70, y=-100, z=0, width=140, height=140, shape="circle"),
        make_box("t2-ling", text="Linguistic information", x=110, y=-100, z=0, width=140, height=140, shape="circle"),
        make_box("t2-btcatex", text="BTCatex", x=480, y=-100, z=0, width=170, height=140, shape="hexagon", fill_color="#d96b6b", border_color="#991b1b"),
        make_box("t2-pairs", text="Aligned sentence pairs + pairing errors", x=-200, y=-310, z=0, width=240, height=110, shape="cylinder", border_color="#6d28d9"),
        make_box("t2-q2", text="Which of these sentence pairs are already in BTCatex?", x=190, y=-310, z=0, width=260, height=90, shape="pentagon", fill_color="#d96b6b", border_color="#991b1b"),
        make_box("t2-diff", text="Disaggregate by method + compare diffs", x=-200, y=-480, z=0, width=180, height=96, shape="rect", border_color="#991b1b"),
    ]
    conns = [
        make_connector("t2c-1", "t2-q1", "t2-it"),
        make_connector("t2c-2", "t2-q1", "t2-de"),
        make_connector("t2c-3", "t2-it", "t2-strat"),
        make_connector("t2c-4", "t2-de", "t2-strat"),
        make_connector("t2c-5", "t2-strat", "t2-sid"),
        make_connector("t2c-6", "t2-strat", "t2-align"),
        make_connector("t2c-7", "t2-strat", "t2-lineno"),
        make_connector("t2c-8", "t2-strat", "t2-ling"),
        make_connector("t2c-9", "t2-sid", "t2-pairs"),
        make_connector("t2c-10", "t2-align", "t2-pairs"),
        make_connector("t2c-11", "t2-lineno", "t2-pairs"),
        make_connector("t2c-12", "t2-ling", "t2-pairs"),
        make_connector("t2c-13", "t2-btcatex", "t2-q1"),
        make_connector("t2c-14", "t2-btcatex", "t2-q2"),
        make_connector("t2c-15", "t2-q2", "t2-pairs"),
        make_connector("t2c-16", "t2-pairs", "t2-diff"),
    ]
    return make_doc(boxes, conns, mode="2d", active_plane="xy")


def sample_themis2_3d_colliding() -> dict[str, Any]:
    """Colliding 3D variant of Themis 2.jpg: yellow sticky note sits at z=120 over Sentence ID (z=0)."""
    doc = sample_themis2_2d_noncolliding()
    doc["mode"] = "3d"
    doc["boxes"]["t2-sticky"]["x"] = -470
    doc["boxes"]["t2-sticky"]["y"] = -60
    doc["boxes"]["t2-sticky"]["z"] = 120
    doc["boxes"]["t2-q1"]["z"] = 60
    doc["boxes"]["t2-btcatex"]["z"] = 90
    doc["boxes"]["t2-pairs"]["z"] = 40
    return doc


def load_workspace_sample_or_fallback(filename: str, fallback_fn) -> dict[str, Any]:
    candidate = WORKSPACE_ROOT / "samples" / filename
    if candidate.is_file():
        return load_sample_json(filename)
    return fallback_fn()

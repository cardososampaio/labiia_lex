"""Portable, auditable data bundles for the interactive result viewer."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence
from urllib.parse import quote
from uuid import uuid4

import numpy as np

from ..core.artifact_manifest import create_manifest
from ..core.json_io import atomic_write_json, canonical_json_sha256
from ..core.corpus import Corpus
from ._extras_common import parse_etoile_token


_NODE_FIELDS = (
    "id", "label", "node_type", "community", "frequency_units",
    "frequency_occurrences", "degree", "weighted_degree", "betweenness",
    "closeness", "eigenvector", "x", "y", "metadata_variable", "metadata_value",
)
_EDGE_FIELDS = (
    "id", "source", "target", "edge_type", "metric_name", "raw_weight",
    "display_weight", "details_json",
)


def _finite_number(value: Any, *, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be finite") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _graph_digest(payload: Mapping[str, Any]) -> str:
    return canonical_json_sha256(payload)


def build_graph_payload(
    nodes: Sequence[Mapping[str, Any]],
    edges: Sequence[Mapping[str, Any]],
    *,
    analysis_id: str,
    analysis_type: str,
    provenance: Mapping[str, Any] | None = None,
    graph_kind: str = "cooccurrence",
    unit_kind: str = "uce",
) -> dict[str, Any]:
    """Normalize and validate a typed graph before it can be published."""
    normalized_nodes: list[dict[str, Any]] = []
    node_ids: set[str] = set()
    for raw in nodes:
        node_id = str(raw.get("id", "")).strip()
        label = str(raw.get("label", "")).strip()
        node_type = str(raw.get("node_type", "")).strip()
        if not node_id or not label or node_type not in {
            "word", "entity", "topic", "term", "metadata_category"
        }:
            raise ValueError("node id, label and supported node_type are required")
        if node_id in node_ids:
            raise ValueError(f"duplicate node id: {node_id}")
        node_ids.add(node_id)
        node: dict[str, Any] = {
            "id": node_id,
            "label": label,
            "node_type": node_type,
            "community": raw.get("community"),
            "frequency_units": None if raw.get("frequency_units", raw.get("frequency")) is None else max(0, int(raw.get("frequency_units", raw.get("frequency", 0)) or 0)),
            "frequency_occurrences": None if raw.get("frequency_occurrences", raw.get("frequency")) is None else max(0, int(raw.get("frequency_occurrences", raw.get("frequency", 0)) or 0)),
            "metrics": {},
            "position": None,
        }
        metrics = raw.get("metrics", {})
        if isinstance(metrics, Mapping):
            for key, value in metrics.items():
                if value is not None:
                    node["metrics"][str(key)] = _finite_number(value, name=f"node metric {key}")
        x, y = raw.get("x"), raw.get("y")
        if isinstance(raw.get("position"), Mapping):
            x = raw["position"].get("x", x)
            y = raw["position"].get("y", y)
        if x is not None and y is not None:
            node["position"] = {
                "x": _finite_number(x, name="node x"),
                "y": _finite_number(y, name="node y"),
            }
        metadata = raw.get("metadata")
        if isinstance(metadata, Mapping):
            node["metadata"] = {str(key): str(value) for key, value in metadata.items()}
        normalized_nodes.append(node)
    normalized_nodes.sort(key=lambda item: item["id"])

    normalized_edges: list[dict[str, Any]] = []
    for raw in edges:
        source, target = str(raw.get("source", "")), str(raw.get("target", ""))
        weight = _finite_number(raw.get("raw_weight", raw.get("weight", 1.0)), name="edge weight")
        if source not in node_ids or target not in node_ids:
            raise ValueError(f"edge endpoint is missing: {source} -> {target}")
        edge_type = str(raw.get("edge_type", "cooccurrence"))
        metric_name = str(raw.get("metric_name", "cooccurrence_count"))
        raw_details = raw.get("details", {})
        raw_details = raw_details if isinstance(raw_details, Mapping) else {}
        normalized_edges.append({
            "id": str(raw.get("id", "")),
            "source": source,
            "target": target,
            "edge_type": edge_type,
            "metric_name": metric_name,
            "raw_weight": weight,
            "display_weight": max(0.0, _finite_number(
                raw.get("display_weight", weight), name="display weight"
            )),
            "details": {
                str(key): (value if isinstance(value, (str, bool, int)) else _finite_number(value, name=f"edge detail {key}"))
                for key, value in raw_details.items() if value is not None
            },
        })
    normalized_edges.sort(key=lambda item: (item["source"], item["target"], item["edge_type"], item["raw_weight"]))
    for index, edge in enumerate(normalized_edges):
        if not edge["id"]:
            edge["id"] = f"edge:{index}"

    payload: dict[str, Any] = {
        "schema_version": 1,
        "analysis_id": str(analysis_id),
        "analysis_type": str(analysis_type).lower(),
        "graph_kind": str(graph_kind),
        "unit_kind": str(unit_kind),
        "provenance": dict(provenance or {}),
        "nodes": normalized_nodes,
        "edges": normalized_edges,
    }
    payload["graph_hash"] = _graph_digest(payload)
    return payload


GEPHI_CANVAS_WIDTH = 4000.0


def _read_network_render_points(result: Any) -> dict[str, dict[str, Any]]:
    """Pontos finais da rede estática (network_render_points.csv), em unidades
    do explorador: largura de GEPHI_CANVAS_WIDTH e eixo y para baixo."""
    image = getattr(result, "graph_image_path", None)
    if not image:
        return {}
    path = Path(image).with_name("network_render_points.csv")
    if not path.is_file():
        return {}
    rows = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                rows.append((str(row["node"]), float(row["x"]), float(row["y"]),
                             float(row["font_data"]), str(row.get("color") or "")))
            except (KeyError, TypeError, ValueError):
                continue
    if len(rows) < 2:
        return {}
    xs = [r[1] for r in rows]
    ys = [r[2] for r in rows]
    span = max(max(xs) - min(xs), 1e-9)
    scale = GEPHI_CANVAS_WIDTH / span
    cx, cy = (max(xs) + min(xs)) / 2.0, (max(ys) + min(ys)) / 2.0
    return {
        node: {"x": (x - cx) * scale, "y": -(y - cy) * scale, "font": font * scale, "color": color}
        for node, x, y, font, color in rows
    }


def build_readable_map_graph(result: Any, *, analysis_id: str, analysis_type: str = "thematic_map") -> dict[str, Any]:
    """Rede de expressões do Mapa Temático, nos mesmos lugares da figura."""
    image = Path(getattr(result, "expression_network_image_path"))
    points_path = image.with_name(f"{image.stem}_render_points.csv")
    if not points_path.is_file():
        raise ValueError("a figura da rede não gravou as posições finais")
    rows = list(csv.DictReader(points_path.open("r", encoding="utf-8", newline="")))
    if not rows:
        raise ValueError("rede de expressões vazia")
    xs = [float(r["x"]) for r in rows]
    ys = [float(r["y"]) for r in rows]
    span_x = max(max(xs) - min(xs), 1e-9)
    scale = GEPHI_CANVAS_WIDTH / span_x
    cx, cy = (max(xs) + min(xs)) / 2.0, (max(ys) + min(ys)) / 2.0
    frequency = {}
    nodes_csv = getattr(result, "nodes_csv_path", None)
    if nodes_csv and Path(nodes_csv).is_file():
        with Path(nodes_csv).open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle, delimiter=";"):
                try:
                    frequency[str(row.get("node_id"))] = int(float(row.get("frequency") or 0))
                except ValueError:
                    pass
    nodes = []
    for row in rows:
        node = str(row["node"])
        community = row.get("community")
        nodes.append({
            "id": f"word:{node}",
            "label": node,
            "node_type": "word",
            "community": int(community) if str(community or "").strip().lstrip("-").isdigit() else None,
            "frequency": frequency.get(node, 0),
            "x": (float(row["x"]) - cx) * scale,
            "y": -(float(row["y"]) - cy) * scale,
            "metadata": {
                "radius": f"{float(row['radius_y']) * scale:.3f}",
                "font": f"{float(row['font']) * scale:.3f}" if row.get("font") else "0",
                "color": str(row.get("color") or ""),
            },
        })
    known = {n["label"] for n in nodes}
    edges = []
    edges_csv = getattr(result, "edges_csv_path", None)
    if edges_csv and Path(edges_csv).is_file():
        with Path(edges_csv).open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle, delimiter=";"):
                source, target = str(row.get("source")), str(row.get("target"))
                if source in known and target in known:
                    edges.append({
                        "source": f"word:{source}", "target": f"word:{target}",
                        "weight": float(row.get("association_weight") or 0.0),
                        "edge_type": "cooccurrence", "metric_name": "equivalence_index",
                    })
    return build_graph_payload(
        nodes, edges, analysis_id=analysis_id, analysis_type=analysis_type,
        graph_kind="readable_map",
        provenance={"backend": "readable_network_plot", "layout_algorithm": "label_adjust"},
    )


def build_network_graph(
    result: Any,
    *,
    analysis_id: str,
    analysis_type: str = "network_text",
) -> dict[str, Any]:
    """Adapt an existing network result without recalculating its metrics."""
    points = _read_network_render_points(result)
    nodes = []
    for row in getattr(result, "nodes_table", []) or []:
        label = str(row.get("label", row.get("id", "")))
        node_id = str(row.get("id", label))
        point = points.get(node_id)
        if points:
            # Mesmo desenho da figura estática: posição e tamanho finais do
            # rótulo; termos que a figura omitiu por sobreposição ficam ocultos.
            row = dict(row)
            row["x"], row["y"] = (point["x"], point["y"]) if point else (None, None)
        nodes.append({
            "id": f"word:{node_id}",
            "label": label,
            "node_type": "word",
            "community": row.get("community"),
            "frequency": row.get("frequency", 0),
            "metrics": {
                key: row.get(key)
                for key in ("degree", "weighted_degree", "betweenness", "closeness", "eigenvector")
                if row.get(key) is not None
            },
            "x": row.get("x"),
            "y": row.get("y"),
            **({"metadata": {
                "font": f"{point['font']:.3f}" if point else "0",
                "color": point["color"] if point else "",
                "hidden": "0" if point else "1",
            }} if points else {}),
        })
    edges = [
        {
            "source": f"word:{row.get('source')}",
            "target": f"word:{row.get('target')}",
            "weight": row.get("weight", 1.0),
            "edge_type": "cooccurrence",
            "metric_name": "cooccurrence_weight",
        }
        for row in (getattr(result, "edges_table", []) or [])
    ]
    return build_graph_payload(
        nodes, edges,
        analysis_id=analysis_id,
        analysis_type=analysis_type,
        graph_kind="gephi_map" if points else "cooccurrence",
        provenance={
            "backend": str(getattr(result, "layout_backend_used", "existing-network-result")),
            "layout_algorithm": str(getattr(result, "layout_algorithm", "existing")),
        },
    )


def build_similitude_graph(result: Any, *, analysis_id: str) -> dict[str, Any]:
    """Adapt the actual in-memory similitude graph, preserving an MST when used."""
    data = getattr(result, "graph_data", None)
    graph = getattr(data, "graph", None)
    if graph is None:
        raise ValueError("o resultado de similitude não contém o grafo calculado")
    communities = getattr(data, "communities", {}) or {}
    metrics = getattr(data, "metrics", {}) or {}
    raw_frequencies = getattr(data, "term_frequencies", None)
    frequencies = list(raw_frequencies) if raw_frequencies is not None else []
    vocabulary = list(getattr(data, "vocabulary", []) or [])
    nodes = []
    for index, term in enumerate(vocabulary):
        attrs = graph.nodes[term] if term in graph else {}
        position = (getattr(data, "positions", {}) or {}).get(term)
        metric = metrics.get(term, {}) if isinstance(metrics, Mapping) else {}
        frequency = attrs.get("frequency", frequencies[index] if index < len(frequencies) else 0)
        nodes.append({
            "id": f"term:{quote(str(term), safe='')}", "label": str(term), "node_type": "term",
            "community": communities.get(term), "frequency": frequency,
            "metrics": metric,
            "position": {"x": position[0], "y": position[1]} if position is not None else None,
        })
    edges = []
    for source, target, attrs in graph.edges(data=True):
        weight = attrs.get("weight", attrs.get("value", 1.0))
        edges.append({
            "source": f"term:{quote(str(source), safe='')}",
            "target": f"term:{quote(str(target), safe='')}",
            "weight": weight,
            "display_weight": abs(_finite_number(weight, name="similitude weight")),
            "edge_type": "cooccurrence",
            "metric_name": str(getattr(getattr(data, "config", None), "coefficient", "association")),
        })
    return build_graph_payload(
        nodes, edges, analysis_id=analysis_id, analysis_type="similarity",
        graph_kind="similitude_mst" if bool(getattr(data, "is_mst", False)) else "similitude",
        unit_kind="uce",
        provenance={
            "backend": str(getattr(result, "backend_used", "unknown")),
            "coefficient": str(getattr(getattr(data, "config", None), "coefficient", "unknown")),
            "is_mst": bool(getattr(data, "is_mst", False)),
        },
    )


def _read_afc2dl_points(result: Any) -> list[dict[str, Any]]:
    """Pontos exportados pelo R junto do AFC2DL (``afc2dl_points.csv``).

    Termos que o R deixou de fora por sobreposição (``*_notplotted.csv``)
    também ficam fora, para o mapa inicial coincidir com a imagem.
    """
    anchor = getattr(result, "afc_row_path", None) or getattr(result, "chistable_path", None)
    if not anchor:
        return []
    folder = Path(anchor).parent
    points_path = folder / "afc2dl_points.csv"
    if not points_path.exists():
        return []
    hidden: set[str] = set()
    notplotted = getattr(result, "afc2dl_notplotted_path", None)
    if notplotted and Path(notplotted).exists():
        with Path(notplotted).open(encoding="utf-8", errors="replace", newline="") as handle:
            for row in csv.reader(handle, delimiter=";"):
                if len(row) > 1 and row[1].strip():
                    hidden.add(row[1].strip())
    points: list[dict[str, Any]] = []
    with points_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            term = str(row.get("term") or "").strip()
            if not term or term in hidden:
                continue
            try:
                points.append({
                    "term": term,
                    "x": _finite_number(row["x"], name="AFC x"),
                    "y": _finite_number(row["y"], name="AFC y"),
                    "classe": int(float(row["classe"])),
                    "chi2": _finite_number(row["chi2"], name="AFC chi2"),
                    "cex": _finite_number(row["cex"], name="AFC cex"),
                    "color": str(row.get("color") or "").strip(),
                })
            except (KeyError, TypeError, ValueError):
                continue
    return points


def build_chd_graph(result: Any, runner: Any, *, analysis_id: str) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Create topic/term nodes using only the effective CHD assignments."""
    class_map = getattr(runner, "_effective_class_uce_map", {}) or {}
    profiles = getattr(result, "profiles", {}) or {}
    class_sizes = getattr(result, "class_sizes", {}) or {}
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    rankings: list[dict[str, Any]] = []
    terms: dict[str, dict[str, Any]] = {}
    memberships: list[dict[str, Any]] = []
    assigned: set[int] = set()
    for class_id in sorted(int(value) for value in class_sizes):
        topic_id = f"topic:chd:{class_id}"
        uce_ids = sorted({int(value) for value in class_map.get(class_id, class_map.get(str(class_id), []))})
        assigned.update(uce_ids)
        nodes.append({"id": topic_id, "label": f"Classe {class_id}", "node_type": "topic",
                      "community": class_id, "frequency_units": len(uce_ids) or int(class_sizes.get(class_id, 0))})
        memberships.extend({"unit_id": uce_id, "topic_id": topic_id, "weight": 1.0, "is_primary": True}
                           for uce_id in uce_ids)
        for rank, row in enumerate(profiles.get(class_id, []), start=1):
            if len(row) < 2:
                continue
            term, score = str(row[0]), _finite_number(row[1], name="CHD term score")
            term_id = f"term:{quote(term.casefold(), safe='')}"
            terms.setdefault(term_id, {"id": term_id, "label": term, "node_type": "term"})
            edges.append({"source": topic_id, "target": term_id, "weight": score,
                          "display_weight": abs(score), "edge_type": "topic_term", "metric_name": "chi2_nativo"})
            rankings.append({"topic_id": topic_id, "term_id": term_id, "metric": "chi2_nativo",
                             "value": score, "rank": rank})
    graph_kind = "topic_term"
    afc_points = _read_afc2dl_points(result)
    if afc_points:
        # Mapa igual ao AFC2DL: termos nas coordenadas da AFC, cor da classe
        # de maior qui2 e tamanho do R; sem arestas classe-termo, que viram
        # uma roda ilegível. As classes ficam no centro de seus termos.
        graph_kind = "afc_map"
        edges = []
        terms = {}
        centroids: dict[int, list[tuple[float, float]]] = {}
        class_colors: dict[int, str] = {}
        for point in afc_points:
            term_id = f"term:{quote(point['term'].casefold(), safe='')}"
            terms[term_id] = {
                "id": term_id, "label": point["term"], "node_type": "term",
                "community": point["classe"],
                "metrics": {"chi2": point["chi2"], "label_scale": point["cex"]},
                "metadata": {"color": point["color"]} if point["color"] else None,
                # Eixo y da tela cresce para baixo; o da AFC, para cima.
                "position": {"x": point["x"], "y": -point["y"]},
            }
            centroids.setdefault(point["classe"], []).append((point["x"], -point["y"]))
            if point["color"]:
                class_colors.setdefault(point["classe"], point["color"])
        for node in nodes:
            if node.get("node_type") == "topic":
                class_id = int(node.get("community") or 0)
                if class_id in class_colors:
                    node["metadata"] = {"color": class_colors[class_id]}
                coords = centroids.get(class_id)
                if coords:
                    node["position"] = {
                        "x": sum(x for x, _y in coords) / len(coords),
                        "y": sum(y for _x, y in coords) / len(coords),
                    }
    nodes.extend(terms.values())
    graph = build_graph_payload(
        nodes, edges, analysis_id=analysis_id, analysis_type="chd", graph_kind=graph_kind,
        unit_kind="uce", provenance={
            "classification_engine": str(getattr(result, "classification_engine", "unknown")),
            "unclassified_uces": max(0, sum(len(getattr(uci, "uces", ()) or ()) for uci in getattr(getattr(runner, "corpus", None), "ucis", ())) - len(assigned)),
            "score_note": "chi2_nativo são perfis lexicais da CHD, não p-valores por UCE.",
        },
    )
    return graph, memberships, rankings


def write_result_explorer_bundle(
    directory: str | Path,
    result: Any,
    corpus: Corpus,
    *,
    analysis_type: str,
    runner: Any = None,
    params: Mapping[str, Any] | None = None,
) -> Path:
    """Build the interactive view from an existing result object and corpus."""
    analysis_id = uuid4().hex
    memberships: list[dict[str, Any]] = []
    rankings: list[dict[str, Any]] = []
    if hasattr(result, "nodes_table") and hasattr(result, "edges_table"):
        graph = build_network_graph(result, analysis_id=analysis_id, analysis_type=analysis_type)
    elif getattr(result, "graph_data", None) is not None:
        graph = build_similitude_graph(result, analysis_id=analysis_id)
    elif hasattr(result, "profiles") and hasattr(result, "class_sizes"):
        graph, memberships, rankings = build_chd_graph(result, runner, analysis_id=analysis_id)
    elif getattr(result, "model_result", None) is not None:
        graph, memberships, rankings = build_lda_graph(result, analysis_id=analysis_id)
    elif getattr(result, "expression_network_image_path", None) is not None:
        graph = build_readable_map_graph(result, analysis_id=analysis_id, analysis_type=analysis_type)
    else:
        raise ValueError(f"não há adaptador de explorador para {analysis_type}")
    provenance = graph.get("provenance")
    if isinstance(provenance, dict):
        provenance["parameters"] = dict(params or {})
        payload = dict(graph)
        payload.pop("graph_hash", None)
        graph["graph_hash"] = _graph_digest(payload)
    root = Path(directory).resolve()
    root.mkdir(parents=True, exist_ok=True)
    manifest = write_explorer_bundle(root, graph, corpus, memberships=memberships, term_rankings=rankings)
    intertopic = getattr(result, "intertopic_json_path", None)
    if intertopic is not None and Path(intertopic).is_file():
        # O LDA abre primeiro no mapa de distância entre tópicos (LDAvis).
        (root / "intertopic.json").write_bytes(Path(intertopic).read_bytes())
    return manifest


LDA_TERMS_PER_TOPIC = 30


def build_lda_graph(result: Any, *, analysis_id: str) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Adapt native LDA beta/gamma values, assigning evidence at document level."""
    model = getattr(result, "model_result", None)
    if model is None:
        raise ValueError("o resultado LDA não contém beta/gamma")
    topics = list(getattr(model, "topic_terms", []) or [])
    labels = list(getattr(model, "topic_labels", []) or [])
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    rankings: list[dict[str, Any]] = []
    terms: dict[str, dict[str, Any]] = {}
    for index, topic in enumerate(topics):
        topic_index = int(getattr(topic, "topic_id", index))
        topic_id = f"topic:lda:{topic_index + 1}"
        topic_label = str(getattr(topic, "label", "") or (labels[topic_index] if topic_index < len(labels) else f"Tópico {topic_index + 1}"))
        nodes.append({"id": topic_id, "label": topic_label, "node_type": "topic", "community": topic_index + 1})
        # O backend R devolve beta de todo o vocabulário; a rede só precisa dos
        # termos mais prováveis de cada tópico (o mapa entre tópicos usa o resto).
        top_pairs = sorted(getattr(topic, "terms", []) or [], key=lambda pair: -float(pair[1]))[:LDA_TERMS_PER_TOPIC]
        for rank, pair in enumerate(top_pairs, start=1):
            term, beta = str(pair[0]), _finite_number(pair[1], name="LDA beta")
            term_id = f"term:{quote(term.casefold(), safe='')}"
            terms.setdefault(term_id, {"id": term_id, "label": term, "node_type": "term"})
            edges.append({"source": topic_id, "target": term_id, "weight": beta,
                          "edge_type": "topic_term", "metric_name": "beta_lda"})
            rankings.append({"topic_id": topic_id, "term_id": term_id, "metric": "beta_lda", "value": beta, "rank": rank})
    nodes.extend(terms.values())
    memberships: list[dict[str, Any]] = []
    for row in getattr(model, "doc_topic_rows", []) or []:
        probabilities = [max(0.0, _finite_number(value, name="LDA gamma"))
                         for value in getattr(row, "topic_probabilities", [])]
        if not probabilities:
            continue
        primary = max(range(len(probabilities)), key=lambda idx: (probabilities[idx], -idx))
        for index, probability in enumerate(probabilities):
            if probability <= 0:
                continue
            memberships.append({"unit_id": int(row.doc_id), "topic_id": f"topic:lda:{index + 1}",
                                "weight": probability, "is_primary": index == primary})
    primary_counts = Counter(row["topic_id"] for row in memberships if row["is_primary"])
    for node in nodes:
        if node["node_type"] == "topic":
            node["frequency_units"] = primary_counts.get(node["id"], 0)
    graph = build_graph_payload(
        nodes, edges, analysis_id=analysis_id, analysis_type="lda", graph_kind="topic_term",
        unit_kind="uci", provenance={"backend": str(getattr(model, "backend", "unknown")),
                                       "membership_note": "probabilidades gamma por documento; argmax só define a contagem principal."},
    )
    return graph, memberships, rankings


def _write_csv(path: Path, fieldnames: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _corpus_rows(corpus: Corpus):
    uci_by_uce: dict[int, int] = {}
    for uci in corpus.ucis:
        for uce in uci.uces:
            uci_by_uce[int(uce.ident)] = int(uci.ident)
    for uce_id, text in corpus.get_uces():
        yield int(uce_id), uci_by_uce.get(int(uce_id)), str(text or "")


def _compute_topic_unit_scores(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    """Compute sparse lexical relevance, TF-IDF representativity and specificity."""
    from scipy.sparse import coo_matrix
    from sklearn.feature_extraction.text import TfidfTransformer

    units = [int(row[0]) for row in connection.execute("SELECT id FROM units ORDER BY ordinal,id")]
    memberships: dict[str, list[int]] = defaultdict(list)
    primary_memberships: dict[str, list[int]] = defaultdict(list)
    for unit_id, topic_id, is_primary in connection.execute(
        "SELECT unit_id,topic_id,is_primary FROM memberships ORDER BY topic_id,unit_id"
    ):
        memberships[str(topic_id)].append(int(unit_id))
        if bool(is_primary):
            primary_memberships[str(topic_id)].append(int(unit_id))
    if not units or not memberships:
        return []
    unit_index = {unit_id: index for index, unit_id in enumerate(units)}
    terms = sorted({str(row[0]) for row in connection.execute("SELECT DISTINCT term FROM unit_lexemes")})
    term_index = {term: index for index, term in enumerate(terms)}
    occurrence_rows = [
        (unit_index[int(unit_id)], term_index[str(term)], int(count))
        for unit_id, term, count in connection.execute("SELECT unit_id,term,count FROM unit_lexemes")
        if int(unit_id) in unit_index and str(term) in term_index
    ]
    if not occurrence_rows or not terms:
        return []
    rows, columns, values = zip(*occurrence_rows, strict=True)
    matrix = coo_matrix((values, (rows, columns)), shape=(len(units), len(terms)), dtype=np.float64).tocsr()
    matrix.sum_duplicates()
    token_totals = np.asarray(matrix.sum(axis=1)).ravel()
    totals_by_topic: dict[str, int] = {}
    indices_by_topic: dict[str, np.ndarray] = {}
    for topic_id, topic_units in primary_memberships.items():
        indices = np.asarray([unit_index[unit_id] for unit_id in topic_units if unit_id in unit_index], dtype=np.int64)
        if indices.size:
            indices_by_topic[topic_id] = indices
            totals_by_topic[topic_id] = int(token_totals[indices].sum())
    nonempty_lengths = [value for value in totals_by_topic.values() if value > 0]
    average_topic_length = float(np.mean(nonempty_lengths)) if nonempty_lengths else 0.0
    global_counts = np.asarray(matrix.sum(axis=0)).ravel()
    presence = matrix.copy()
    presence.data[:] = 1.0
    tfidf = TfidfTransformer(norm="l2", use_idf=True, smooth_idf=True).fit_transform(matrix)
    results: list[dict[str, Any]] = []
    for topic_id, profile_indices in indices_by_topic.items():
        candidate_indices = np.asarray(
            [unit_index[unit_id] for unit_id in memberships[topic_id] if unit_id in unit_index], dtype=np.int64
        )
        if not candidate_indices.size:
            continue
        topic_matrix = matrix[profile_indices]
        topic_counts = np.asarray(topic_matrix.sum(axis=0)).ravel()
        topic_length = float(topic_counts.sum())
        if topic_length <= 0:
            continue
        lexical_weights = np.zeros(len(terms), dtype=np.float64)
        present = topic_counts > 0
        lexical_weights[present] = (topic_counts[present] / topic_length) * np.log(
            1.0 + average_topic_length / np.maximum(global_counts[present], 1.0)
        )
        candidate_matrix = matrix[candidate_indices]
        lexical_raw = np.asarray(candidate_matrix @ lexical_weights).ravel() / np.maximum(token_totals[candidate_indices], 1.0)
        topic_tfidf = tfidf[profile_indices]
        centroid = topic_tfidf.mean(axis=0)
        centroid_norm = float(np.linalg.norm(centroid))
        if centroid_norm > 0:
            centroid = centroid / centroid_norm
        similarity_raw = np.asarray(tfidf[candidate_indices] @ centroid.T).ravel()

        topic_presence_counts = np.asarray(presence[profile_indices].sum(axis=0)).ravel()
        outside = np.ones(len(units), dtype=bool)
        outside[profile_indices] = False
        outside_presence = np.asarray(presence[outside].sum(axis=0)).ravel()
        in_n = int(profile_indices.size)
        out_n = int(outside.sum())
        specificity_weights = np.zeros(len(terms), dtype=np.float64)
        for term_idx in range(len(terms)):
            a = float(topic_presence_counts[term_idx])
            b = in_n - a
            c = float(outside_presence[term_idx])
            d = out_n - c
            total = a + b + c + d
            denominator = (a + b) * (c + d) * (a + c) * (b + d)
            if denominator > 0 and a / max(a + b, 1.0) > c / max(c + d, 1.0):
                specificity_weights[term_idx] = total * (a * d - b * c) ** 2 / denominator
        specificity_raw = np.asarray(candidate_matrix @ specificity_weights).ravel() / np.maximum(token_totals[candidate_indices], 1.0)

        for metric, raw_values in (("N-TF-IDF", lexical_raw), ("N-Simi", similarity_raw),
                                   ("Especificidade", specificity_raw)):
            positive_max = float(np.maximum(raw_values, 0.0).max(initial=0.0))
            for local_idx, value in zip(candidate_indices, raw_values, strict=True):
                raw = float(value)
                normalized = max(0.0, raw) / positive_max if positive_max > 0 else 0.0
                results.append({"unit_id": units[int(local_idx)], "topic_id": topic_id,
                                "metric": metric, "value": raw, "normalized_value": normalized})
    return results


def _append_topic_metadata_associations(
    connection: sqlite3.Connection,
    graph: dict[str, Any],
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> None:
    """Add bounded, document-level associations for valid single-value metadata."""
    import re
    from scipy.stats import chi2_contingency, fisher_exact

    topics = [node for node in nodes if node.get("node_type") == "topic"]
    if not topics:
        return
    documents = {
        int(row[0]) for row in connection.execute("SELECT DISTINCT uci_id FROM units WHERE uci_id IS NOT NULL")
    }
    if len(documents) < 4:
        return
    topic_documents: dict[str, set[int]] = defaultdict(set)
    for uci_id, topic_id in connection.execute(
        "SELECT DISTINCT u.uci_id,m.topic_id FROM memberships m JOIN units u ON u.id=m.unit_id "
        "WHERE u.uci_id IS NOT NULL AND m.is_primary=1"
    ):
        topic_documents[str(topic_id)].add(int(uci_id))

    values_by_variable: dict[str, dict[int, set[str]]] = defaultdict(lambda: defaultdict(set))
    for uci_id, variable, value in connection.execute(
        "SELECT DISTINCT uci_id,variable,value FROM unit_metadata WHERE uci_id IS NOT NULL"
    ):
        values_by_variable[str(variable)].setdefault(int(uci_id), set()).add(str(value))
    excluded_name = re.compile(r"(^|[_-])(id|ident|identifier|uuid|codigo|cod|data|date|ano|year)([_-]|$)", re.I)
    date_value = re.compile(r"^(?:\d{4}([/-]\d{1,2}){0,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})$")
    category_nodes: list[dict[str, Any]] = []
    category_ids: dict[tuple[str, str], str] = {}
    prepared: dict[str, tuple[dict[str, set[int]], set[int]]] = {}
    for variable, docs in values_by_variable.items():
        categories = {value for values in docs.values() for value in values}
        if not categories or len(categories) > 30 or len(categories) > len(documents) / 2:
            continue
        if excluded_name.search(variable) or any(date_value.fullmatch(value) for value in categories):
            continue
        multi_value = any(len(values) > 1 for doc_id, values in docs.items() if doc_id in documents)
        single_by_doc = {doc_id: next(iter(values)) for doc_id, values in docs.items()
                         if doc_id in documents and len(values) == 1}
        category_docs: dict[str, set[int]] = defaultdict(set)
        single_category_docs: dict[str, set[int]] = defaultdict(set)
        for doc_id, values in docs.items():
            if doc_id in documents:
                for value in values:
                    category_docs[value].add(doc_id)
        for doc_id, value in single_by_doc.items():
            single_category_docs[value].add(doc_id)
        for value in sorted(categories):
            node_id = f"metadata:{quote(variable, safe='')}:{quote(value, safe='')}"
            category_ids[(variable, value)] = node_id
            category_nodes.append({
                "id": node_id, "label": f"{variable} = {value}", "node_type": "metadata_category",
                "frequency_units": len(category_docs[value]), "metadata": {"variable": variable, "value": value},
            })
        eligible_documents = set(single_by_doc)
        if not multi_value and len(single_category_docs) >= 2:
            prepared[variable] = (single_category_docs, eligible_documents)

    tests_by_variable: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for variable, (category_docs, eligible_documents) in prepared.items():
        for topic in topics:
            topic_id = str(topic["id"])
            in_topic = topic_documents.get(topic_id, set()) & eligible_documents
            out_topic = eligible_documents - in_topic
            if not in_topic or not out_topic:
                continue
            for value, cat_docs in category_docs.items():
                a = len(in_topic & cat_docs)
                b = len(in_topic) - a
                c = len(out_topic & cat_docs)
                d = len(out_topic) - c
                if not any((a, b, c, d)):
                    continue
                table = [[a, b], [c, d]]
                try:
                    _chi2, _chi_p, _dof, expected = chi2_contingency(table, correction=False)
                    if float(expected.min()) >= 5.0:
                        _stat, p_value, method = chi2_contingency(table, correction=False)[:3]
                        method = "qui-quadrado de Pearson"
                    else:
                        _odds, p_value = fisher_exact(table, alternative="two-sided")
                        method = "Fisher bilateral"
                except ValueError:
                    continue
                if not math.isfinite(float(p_value)):
                    continue
                positive = (a / max(len(in_topic), 1)) > (c / max(len(out_topic), 1))
                tests_by_variable[variable].append({
                    "topic_id": topic_id, "value": value, "a": a, "b": b, "c": c, "d": d,
                    "p": float(p_value), "method": method, "positive": positive,
                    "weight": a / max(len(in_topic), 1) - c / max(len(out_topic), 1),
                    "topic_documents": len(in_topic), "other_documents": len(out_topic),
                    "category_documents": len(cat_docs),
                })

    significant_edges: list[dict[str, Any]] = []
    for variable, rows in tests_by_variable.items():
        ordered = sorted(enumerate(rows), key=lambda pair: pair[1]["p"])
        q_values = [1.0] * len(rows)
        running = 1.0
        count = len(rows)
        for rank_index in range(count - 1, -1, -1):
            original_index, row = ordered[rank_index]
            running = min(running, row["p"] * count / (rank_index + 1))
            q_values[original_index] = min(1.0, running)
        for row, q_value in zip(rows, q_values, strict=True):
            if not row["positive"] or q_value > 0.05:
                continue
            category_id = category_ids.get((variable, row["value"]))
            if category_id is None:
                continue
            significant_edges.append({
                "id": f"metadata-edge:{quote(row['topic_id'], safe='')}:{quote(category_id, safe='')}",
                "source": row["topic_id"], "target": category_id, "weight": row["weight"],
                "edge_type": "topic_category", "metric_name": "diferença de proporções por UCI",
                "details": {
                    "test": row["method"], "p_value": row["p"], "q_value_bh": q_value,
                    "topic_category": row["a"], "topic_other_category": row["b"],
                    "other_topic_category": row["c"], "other_topic_other_category": row["d"],
                    "topic_documents": row["topic_documents"], "other_documents": row["other_documents"],
                    "category_documents": row["category_documents"], "association_unit": "UCI",
                    "independence_assumption": "cada UCI é uma observação independente",
                },
            })

    if not category_nodes:
        return
    extra = build_graph_payload(
        topics + category_nodes, significant_edges, analysis_id=str(graph.get("analysis_id", "metadata")),
        analysis_type=str(graph.get("analysis_type", "interactive")),
        graph_kind=str(graph.get("graph_kind", "topic_term")), unit_kind=str(graph.get("unit_kind", "uce")),
        provenance={"metadata_association_unit": "UCI"},
    )
    nodes.extend(node for node in extra["nodes"] if node["node_type"] == "metadata_category")
    edges.extend(extra["edges"])
    nodes.sort(key=lambda node: str(node["id"]))
    edges.sort(key=lambda edge: (edge["source"], edge["target"], edge["edge_type"], edge["raw_weight"]))


def write_explorer_bundle(
    directory: str | Path,
    graph: Mapping[str, Any],
    corpus: Corpus,
    *,
    memberships: Iterable[Mapping[str, Any]] = (),
    term_rankings: Iterable[Mapping[str, Any]] = (),
) -> Path:
    """Write a self-contained graph and read-only text evidence database."""
    root = Path(directory).resolve()
    root.mkdir(parents=True, exist_ok=True)
    graph_file = root / "graph.json"
    graph_payload = json.loads(json.dumps(dict(graph), ensure_ascii=False, allow_nan=False))
    nodes, edges = graph_payload.get("nodes", []), graph_payload.get("edges", [])
    has_topics = any(node.get("node_type") == "topic" for node in nodes)
    node_file, edge_file = root / "nodes.csv", root / "edges.csv"

    database = root / "evidence.sqlite"
    database_tmp = root / "evidence.sqlite.tmp"
    database_tmp.unlink(missing_ok=True)
    connection = sqlite3.connect(database_tmp)
    try:
        connection.executescript(
            "CREATE TABLE units (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, uci_id INTEGER, ordinal INTEGER, text TEXT NOT NULL);"
            "CREATE TABLE unit_metadata (uci_id INTEGER NOT NULL, variable TEXT NOT NULL, value TEXT NOT NULL);"
            "CREATE TABLE unit_lexemes (unit_id INTEGER NOT NULL, term TEXT NOT NULL, count INTEGER NOT NULL, PRIMARY KEY(unit_id,term));"
            "CREATE TABLE node_terms (node_id TEXT NOT NULL, unit_id INTEGER NOT NULL, count INTEGER NOT NULL,"
            " PRIMARY KEY(node_id, unit_id));"
            "CREATE TABLE memberships (unit_id INTEGER NOT NULL, topic_id TEXT NOT NULL, weight REAL NOT NULL, is_primary INTEGER NOT NULL,"
            " PRIMARY KEY(unit_id, topic_id));"
            "CREATE TABLE term_rankings (topic_id TEXT NOT NULL, term_id TEXT NOT NULL, metric TEXT NOT NULL, value REAL NOT NULL, rank INTEGER NOT NULL,"
            " PRIMARY KEY(topic_id, term_id, metric));"
            "CREATE TABLE unit_scores (unit_id INTEGER NOT NULL, topic_id TEXT NOT NULL, metric TEXT NOT NULL, value REAL NOT NULL, normalized_value REAL NOT NULL,"
            " PRIMARY KEY(unit_id,topic_id,metric));"
            "CREATE INDEX idx_unit_metadata ON unit_metadata(variable, value, uci_id);"
            "CREATE INDEX idx_lexemes_term ON unit_lexemes(term, unit_id);"
            "CREATE INDEX idx_node_terms_unit ON node_terms(node_id, unit_id);"
            "CREATE INDEX idx_memberships_topic ON memberships(topic_id, is_primary, unit_id);"
            "CREATE INDEX idx_rankings_topic ON term_rankings(topic_id, metric, rank);"
            "CREATE INDEX idx_scores_topic_metric ON unit_scores(topic_id,metric,normalized_value);"
        )
        connection.execute("BEGIN")
        unit_kind = str(graph_payload.get("unit_kind", "uce"))
        uce_to_uci = {int(uce.ident): int(uci.ident) for uci in corpus.ucis for uce in uci.uces}
        corpus_hash = hashlib.sha256()

        def tracked_corpus_rows():
            for uce_id, uci_id, text in _corpus_rows(corpus):
                corpus_hash.update(str(uce_id).encode("ascii"))
                corpus_hash.update(b"\0")
                corpus_hash.update(text.encode("utf-8"))
                corpus_hash.update(b"\n")
                yield uce_id, uci_id, text

        if unit_kind == "uci":
            connection.executemany(
                "INSERT INTO units(id,kind,uci_id,ordinal,text) VALUES(?,?,?,?, '')",
                ((int(uci.ident), "uci", int(uci.ident), index) for index, uci in enumerate(corpus.ucis)),
            )
            connection.execute("CREATE TEMP TABLE unit_text_parts(uci_id INTEGER, ordinal INTEGER, text TEXT)")
            connection.executemany(
                "INSERT INTO unit_text_parts(uci_id,ordinal,text) VALUES(?,?,?)",
                ((int(uci_id), int(uce_id), text) for uce_id, uci_id, text in tracked_corpus_rows() if uci_id is not None),
            )
            connection.execute(
                "UPDATE units SET text=COALESCE((SELECT group_concat(text,char(10)) FROM "
                "(SELECT text FROM unit_text_parts p WHERE p.uci_id=units.uci_id ORDER BY ordinal)), '')"
            )
            connection.execute("DROP TABLE unit_text_parts")
            unit_for_uce = uce_to_uci
        else:
            connection.executemany(
                "INSERT INTO units(id,kind,uci_id,ordinal,text) VALUES(?,?,?,?,?)",
                ((uce_id, "uce", uci_id, uce_id, text) for uce_id, uci_id, text in tracked_corpus_rows()),
            )
            unit_for_uce = {uce_id: uce_id for uce_id, _uci_id, _text in _corpus_rows(corpus)}
        metadata_rows = []
        for uci in corpus.ucis:
            for token in getattr(uci, "etoiles", ()) or ():
                parsed = parse_etoile_token(token)
                if parsed is not None:
                    variable, value = parsed
                    metadata_rows.append((int(uci.ident), variable, value))
        connection.executemany(
            "INSERT INTO unit_metadata(uci_id,variable,value) VALUES(?,?,?)", metadata_rows
        )
        connection.executemany(
            "INSERT OR REPLACE INTO memberships(unit_id,topic_id,weight,is_primary) VALUES(?,?,?,?)",
            ((int(row["unit_id"]), str(row["topic_id"]), _finite_number(row.get("weight", 1.0), name="membership weight"),
              int(bool(row.get("is_primary", False)))) for row in memberships),
        )
        connection.executemany(
            "INSERT OR REPLACE INTO term_rankings(topic_id,term_id,metric,value,rank) VALUES(?,?,?,?,?)",
            ((str(row["topic_id"]), str(row["term_id"]), str(row["metric"]),
              _finite_number(row["value"], name="term ranking"), int(row["rank"])) for row in term_rankings),
        )
        if has_topics:
            _append_topic_metadata_associations(connection, graph_payload, nodes, edges)

        node_term_ids: dict[str, list[str]] = defaultdict(list)
        for node in nodes:
            if node.get("node_type") not in {"word", "term"}:
                continue
            node_term_ids[str(node.get("label", "")).casefold()].append(str(node["id"]))
        form_to_nodes: dict[str, list[str]] = defaultdict(list)
        for form, word in (getattr(corpus, "formes", {}) or {}).items():
            form_key = str(form).casefold()
            lemma_key = str(getattr(word, "lem", "") or "").casefold()
            for term in {form_key, lemma_key}:
                for node_id in node_term_ids.get(term, ()):
                    form_to_nodes[form_key].append(node_id)
        occurrence_rows = []
        lexeme_rows = []
        has_topics = any(node.get("node_type") == "topic" for node in nodes)
        id_to_word = corpus.make_idformes()
        for uce_id, form_id, count in corpus.iter_occurrences():
            word = id_to_word.get(int(form_id))
            if word is None:
                continue
            form = str(getattr(word, "forme", "")).casefold()
            unit_id = unit_for_uce.get(int(uce_id))
            if unit_id is None:
                continue
            if has_topics and int(getattr(word, "act", 1) or 0) == 1:
                lemma = str(getattr(word, "lem", "") or "").casefold()
                lexeme_rows.append((int(unit_id), lemma or form, int(count)))
            for node_id in form_to_nodes.get(form, ()):
                occurrence_rows.append((node_id, int(unit_id), int(count)))
                if len(occurrence_rows) >= 10_000:
                    connection.executemany(
                        "INSERT INTO node_terms(node_id,unit_id,count) VALUES(?,?,?) "
                        "ON CONFLICT(node_id,unit_id) DO UPDATE SET count=count+excluded.count",
                        occurrence_rows,
                    )
                    occurrence_rows.clear()
            if has_topics and len(lexeme_rows) >= 10_000:
                connection.executemany(
                    "INSERT INTO unit_lexemes(unit_id,term,count) VALUES(?,?,?) "
                    "ON CONFLICT(unit_id,term) DO UPDATE SET count=count+excluded.count",
                    lexeme_rows,
                )
                lexeme_rows.clear()
        if occurrence_rows:
            connection.executemany(
                "INSERT INTO node_terms(node_id,unit_id,count) VALUES(?,?,?) "
                "ON CONFLICT(node_id,unit_id) DO UPDATE SET count=count+excluded.count",
                occurrence_rows,
            )
        if has_topics and lexeme_rows:
            connection.executemany(
                "INSERT INTO unit_lexemes(unit_id,term,count) VALUES(?,?,?) "
                "ON CONFLICT(unit_id,term) DO UPDATE SET count=count+excluded.count",
                lexeme_rows,
            )
        for node in nodes:
            if node.get("node_type") in {"word", "term"}:
                units, occurrences = connection.execute(
                    "SELECT COUNT(*),COALESCE(SUM(count),0) FROM node_terms WHERE node_id=?",
                    (str(node["id"]),),
                ).fetchone()
                node["frequency_units"] = int(units)
                node["frequency_occurrences"] = int(occurrences)
        score_rows = _compute_topic_unit_scores(connection) if has_topics else []
        if graph_payload.get("graph_kind") == "embedding_topics" and score_rows:
            neural_scores = {
                (str(topic_id), int(unit_id)): float(weight)
                for unit_id, topic_id, weight in connection.execute(
                    "SELECT unit_id,topic_id,weight FROM memberships WHERE is_primary=1"
                )
            }
            maxima: dict[str, float] = defaultdict(float)
            for row in score_rows:
                if row["metric"] == "N-Simi":
                    row["value"] = neural_scores.get((row["topic_id"], row["unit_id"]), 0.0)
                    maxima[row["topic_id"]] = max(maxima[row["topic_id"]], row["value"], 0.0)
            for row in score_rows:
                if row["metric"] == "N-Simi":
                    maximum = maxima[row["topic_id"]]
                    row["normalized_value"] = max(0.0, row["value"]) / maximum if maximum > 0 else 0.0
        connection.executemany(
            "INSERT INTO unit_scores(unit_id,topic_id,metric,value,normalized_value) VALUES(?,?,?,?,?)",
            ((int(row["unit_id"]), str(row["topic_id"]), str(row["metric"]),
              _finite_number(row["value"], name="unit score"),
              _finite_number(row["normalized_value"], name="normalized unit score")) for row in score_rows),
        )
        connection.commit()
        connection.execute("PRAGMA optimize")
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()

    os.replace(database_tmp, database)
    graph_payload.setdefault("provenance", {})["corpus_sha256"] = corpus_hash.hexdigest()
    graph_payload["provenance"].setdefault("text_source", "texto preparado do corpus analisado")
    has_topics = any(node.get("node_type") == "topic" for node in nodes)
    if has_topics:
        similarity_definition = (
            "cosseno entre embedding da unidade e centroide neural do tópico, proveniente do worker local."
            if graph_payload.get("graph_kind") == "embedding_topics"
            else "cosseno entre TF-IDF da unidade e centroide TF-IDF das unidades principais do tópico."
        )
        graph_payload["provenance"]["interactive_scores"] = {
            "N-TF-IDF": "soma das ocorrências por unidade ponderada por frequência relativa no tópico e log(1 + média de tokens por tópico / frequência global), dividida pelos tokens ativos da unidade; normalizada no tópico.",
            "N-Simi": similarity_definition,
            "Especificidade": "média por token dos chi-quadrados positivos de tabelas presença/ausência tópico×termo, sem correção; normalizada no tópico; não é p-valor da unidade.",
        }
    graph_payload.pop("graph_hash", None)
    graph_payload["graph_hash"] = _graph_digest(graph_payload)
    atomic_write_json(graph_file, graph_payload)
    node_rows = []
    for node in nodes:
        row = {key: node.get(key) for key in _NODE_FIELDS}
        position, metrics = node.get("position") or {}, node.get("metrics") or {}
        row["x"], row["y"] = position.get("x"), position.get("y")
        metadata = node.get("metadata") or {}
        row["metadata_variable"] = metadata.get("variable")
        row["metadata_value"] = metadata.get("value")
        for metric in ("degree", "weighted_degree", "betweenness", "closeness", "eigenvector"):
            row[metric] = metrics.get(metric)
        node_rows.append(row)
    _write_csv(node_file, _NODE_FIELDS, node_rows)
    edge_rows = [{**edge, "details_json": json.dumps(edge.get("details", {}), ensure_ascii=False, allow_nan=False)} for edge in edges]
    _write_csv(edge_file, _EDGE_FIELDS, edge_rows)
    scores_file = root / "unit_scores.csv"
    _write_csv(scores_file, ("unit_id", "topic_id", "metric", "value", "normalized_value"), score_rows)

    manifest = root / "manifest.json"
    create_manifest(
        manifest,
        analysis_type=str(graph_payload.get("analysis_type", "interactive")),
        artifacts={
            "graph": graph_file,
            "nodes": node_file,
            "edges": edge_file,
            "unit_scores": scores_file,
            "evidence": database,
        },
        metadata={"graph_hash": str(graph_payload.get("graph_hash", ""))},
        hash_files=True,
    )
    return manifest


__all__ = [
    "build_graph_payload", "build_network_graph", "build_similitude_graph",
    "build_chd_graph", "build_lda_graph", "write_explorer_bundle", "write_result_explorer_bundle",
]

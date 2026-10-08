"""Native WebView host and narrow evidence bridge for explorer bundles."""

from __future__ import annotations

import base64
from contextlib import closing
import hashlib
import json
import math
import os
import sqlite3
import sys
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Mapping

MAX_PAGE_SIZE = 50
MAX_TEXT_BYTES = 1_048_576
MAX_PNG_BYTES = 25 * 1024 * 1024
_SORT_METRICS = {
    "representatividade": "N-Simi",
    "relevancia": "N-TF-IDF",
    "especificidade": "Especificidade",
}


def _contained_path(root: Path, raw: Any) -> Path:
    if not isinstance(raw, str) or not raw:
        raise ValueError("referência de artefato vazia")
    path = (root / raw).resolve()
    path.relative_to(root.resolve())
    return path


def _atomic_write_json(path: str | Path, payload: Any) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    temporary = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def _canonical_json_sha256(payload: Any) -> str:
    wire = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(wire).hexdigest()


def _validate_manifest(root: Path, manifest: Path) -> dict[str, Any]:
    result: dict[str, Any] = {"ok": False, "errors": [], "missing": [], "empty": [], "hash_mismatch": []}
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise ValueError("versão de manifesto não suportada")
        artifacts = payload.get("artifacts")
        if not isinstance(artifacts, dict):
            raise ValueError("manifesto sem tabela de artefatos")
        for name, row in artifacts.items():
            if not isinstance(row, Mapping):
                raise ValueError("manifesto contém uma referência inválida")
            raw_path = row.get("path")
            if not isinstance(raw_path, str) or Path(raw_path).is_absolute():
                raise ValueError("manifesto contém um caminho não portátil")
            path = _contained_path(root, raw_path)
            required = bool(row.get("required", True))
            if not path.is_file():
                if required:
                    result["missing"].append(str(name))
                continue
            if required and path.stat().st_size == 0:
                result["empty"].append(str(name))
            expected = str(row.get("sha256", "") or "").strip().lower()
            if expected:
                digest = hashlib.sha256()
                with path.open("rb") as handle:
                    for block in iter(lambda: handle.read(1024 * 1024), b""):
                        digest.update(block)
                if digest.hexdigest() != expected:
                    result["hash_mismatch"].append(str(name))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        result["errors"].append(str(exc))
    result["ok"] = not any(result[key] for key in ("errors", "missing", "empty", "hash_mismatch"))
    return result


def validate_explorer_bundle(directory: str | Path) -> tuple[Path, dict[str, Any]]:
    root = Path(directory).resolve()
    manifest = root / "manifest.json"
    report = _validate_manifest(root, manifest)
    if not report["ok"]:
        raise ValueError("pacote do explorador inválido ou incompleto")
    manifest_payload = json.loads(manifest.read_text(encoding="utf-8"))
    for row in manifest_payload.get("artifacts", {}).values():
        if not isinstance(row, Mapping):
            raise ValueError("manifesto do explorador contém uma referência inválida")
        _contained_path(root, row.get("path"))
    payload = json.loads((root / "graph.json").read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ValueError("versão de grafo não suportada")
    expected = str(payload.pop("graph_hash", ""))
    if not expected or _canonical_json_sha256(payload) != expected:
        raise ValueError("hash do grafo não confere")
    payload["graph_hash"] = expected
    node_ids = {str(node.get("id")) for node in payload.get("nodes", [])}
    if any(str(edge.get("source")) not in node_ids or str(edge.get("target")) not in node_ids for edge in payload.get("edges", [])):
        raise ValueError("grafo contém uma ligação sem ponta válida")
    return root, payload


class ExplorerBridge:
    """Expose bounded reads and dialog-based exports to one WebView session.

    Todos os dados ficam em atributos privados: o pywebview percorre
    recursivamente os atributos públicos do js_api e, ao descer pela janela
    nativa (window.native...), travava o explorador.
    """

    def __init__(self, bundle_dir: str | Path, *, window: Any = None, dialogs: bool = True):
        self._root, self._graph = validate_explorer_bundle(bundle_dir)
        self._database = self._root / "evidence.sqlite"
        self._window = window
        self._dialogs = bool(dialogs)
        self._node_ids = {str(node["id"]) for node in self._graph["nodes"]}
        self._edge_by_id = {str(edge["id"]): edge for edge in self._graph["edges"]}

    def _connect(self) -> sqlite3.Connection:
        uri = self._database.as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    def get_node(self, node_id: str) -> dict[str, Any]:
        node = next((row for row in self._graph["nodes"] if row["id"] == str(node_id)), None)
        if node is None:
            raise ValueError("nó não encontrado")
        with closing(self._connect()) as connection:
            counts = connection.execute(
                "SELECT COUNT(DISTINCT unit_id), COALESCE(SUM(count),0) FROM node_terms WHERE node_id=?",
                (node["id"],),
            ).fetchone()
            rankings = []
            if node["node_type"] == "topic":
                membership_count = connection.execute(
                    "SELECT COUNT(DISTINCT unit_id) FROM memberships WHERE topic_id=? AND is_primary=1",
                    (node["id"],),
                ).fetchone()[0]
                rankings = [dict(row) for row in connection.execute(
                    "SELECT metric,value,rank,term_id FROM term_rankings WHERE topic_id=? ORDER BY metric,rank LIMIT 100",
                    (node["id"],),
                )]
            else:
                membership_count = 0
        result = dict(node)
        observed_count = int(membership_count) if node["node_type"] == "topic" else int(counts[0] or 0)
        result["frequency_units"] = max(int(node.get("frequency_units", 0) or 0), observed_count)
        result["frequency_occurrences"] = max(int(node.get("frequency_occurrences", 0) or 0), int(counts[1] or 0))
        if rankings:
            result["term_rankings"] = rankings
        return result

    def _selection_query(self, connection: sqlite3.Connection, selection: Mapping[str, Any]) -> tuple[str, tuple[Any, ...], str]:
        node_id = str(selection.get("node_id", ""))
        if node_id:
            if node_id not in self._node_ids:
                raise ValueError("nó não encontrado")
            node = next(row for row in self._graph["nodes"] if row["id"] == node_id)
            if node.get("node_type") == "topic":
                return (
                    "SELECT u.id AS unit_id,u.uci_id,u.kind AS unit_kind,u.text,m.weight AS score,"
                    "m.weight AS membership_weight,m.topic_id,m.weight AS count "
                    "FROM memberships m JOIN units u ON u.id=m.unit_id "
                    "WHERE m.topic_id=? ORDER BY m.weight DESC,u.id",
                    (node_id,), str(node.get("label", "")),
                )
            if node.get("node_type") == "metadata_category":
                metadata = node.get("metadata", {})
                return (
                    "SELECT u.id AS unit_id,u.uci_id,u.kind AS unit_kind,u.text,1.0 AS score,"
                    "NULL AS membership_weight,NULL AS topic_id,1 AS count FROM units u WHERE EXISTS ("
                    "SELECT 1 FROM unit_metadata md WHERE md.uci_id=u.uci_id AND md.variable=? AND md.value=?) ORDER BY u.id",
                    (str(metadata.get("variable", "")), str(metadata.get("value", ""))),
                    str(metadata.get("value", "")),
                )
            return (
                "SELECT u.id AS unit_id,u.uci_id,u.kind AS unit_kind,u.text,nt.count AS score,"
                "NULL AS membership_weight,NULL AS topic_id,nt.count FROM node_terms nt "
                "JOIN units u ON u.id=nt.unit_id WHERE nt.node_id=? ORDER BY u.id",
                (node_id,),
                str(node.get("label", "")),
            )
        source, target = str(selection.get("source_id", "")), str(selection.get("target_id", ""))
        if source or target:
            if source not in self._node_ids or target not in self._node_ids:
                raise ValueError("extremos da ligação inválidos")
            source_node = next(row for row in self._graph["nodes"] if row["id"] == source)
            target_node = next(row for row in self._graph["nodes"] if row["id"] == target)
            if source_node.get("node_type") == "topic" and target_node.get("node_type") == "metadata_category":
                metadata = target_node.get("metadata", {})
                return (
                    "SELECT u.id AS unit_id,u.uci_id,u.kind AS unit_kind,u.text,m.weight AS score,"
                    "m.weight AS membership_weight,m.topic_id,m.weight AS count FROM memberships m "
                    "JOIN units u ON u.id=m.unit_id WHERE m.topic_id=? AND m.is_primary=1 AND EXISTS ("
                    "SELECT 1 FROM unit_metadata md WHERE md.uci_id=u.uci_id AND md.variable=? AND md.value=?) ORDER BY u.id",
                    (source, str(metadata.get("variable", "")), str(metadata.get("value", ""))),
                    str(metadata.get("value", "")),
                )
            if target_node.get("node_type") == "topic" and source_node.get("node_type") == "metadata_category":
                return self._selection_query(connection, {"source_id": target, "target_id": source})
            if source_node.get("node_type") == "topic" and target_node.get("node_type") in {"word", "term"}:
                return (
                    "SELECT u.id AS unit_id,u.uci_id,u.kind AS unit_kind,u.text,m.weight AS score,"
                    "m.weight AS membership_weight,m.topic_id,nt.count "
                    "FROM memberships m JOIN node_terms nt ON nt.unit_id=m.unit_id "
                    "JOIN units u ON u.id=m.unit_id WHERE m.topic_id=? AND nt.node_id=? ORDER BY m.weight DESC,u.id",
                    (source, target), str(target_node.get("label", "")),
                )
            if target_node.get("node_type") == "topic" and source_node.get("node_type") in {"word", "term"}:
                return self._selection_query(connection, {"source_id": target, "target_id": source})
            return (
                "SELECT u.id AS unit_id,u.uci_id,u.kind AS unit_kind,u.text,MIN(a.count,b.count) AS score,"
                "NULL AS membership_weight,NULL AS topic_id,MIN(a.count,b.count) AS count "
                "FROM node_terms a JOIN node_terms b ON b.unit_id=a.unit_id "
                "JOIN units u ON u.id=a.unit_id WHERE a.node_id=? AND b.node_id=? ORDER BY u.id",
                (source, target),
                "",
            )
        edge_id = str(selection.get("edge_id", ""))
        edge = self._edge_by_id.get(edge_id)
        if edge is not None:
            return self._selection_query(connection, {"source_id": edge["source"], "target_id": edge["target"]})
        raise ValueError("selecione um nó ou uma ligação")

    def get_evidence(
        self,
        selection: Mapping[str, Any],
        page: int = 0,
        page_size: int = MAX_PAGE_SIZE,
        sort_key: str = "id",
        descending: bool = False,
    ) -> dict[str, Any]:
        if not isinstance(selection, Mapping):
            raise ValueError("seleção inválida")
        page = int(page)
        page_size = int(page_size)
        if page < 0 or page > 10_000_000 or not 1 <= page_size <= MAX_PAGE_SIZE:
            raise ValueError("página ou tamanho de página inválido")
        sort_metric = _SORT_METRICS.get(str(sort_key))
        if str(sort_key) not in {*_SORT_METRICS, "id"}:
            raise ValueError("ordenação inválida")
        with closing(self._connect()) as connection:
            base_sql, params, term = self._selection_query(connection, selection)
            total = int(connection.execute(f"SELECT COUNT(*) FROM ({base_sql})", params).fetchone()[0])
            direction = "DESC" if bool(descending) else "ASC"
            if sort_metric:
                ranked_sql = (
                    "SELECT base.*,(SELECT normalized_value FROM unit_scores s "
                    "WHERE s.unit_id=base.unit_id AND s.topic_id=base.topic_id AND s.metric=?) AS rank_score "
                    f"FROM ({base_sql}) base"
                )
                query_params = (sort_metric, *params, page_size, page * page_size)
                order = "rank_score"
            else:
                ranked_sql = f"SELECT base.*,base.score AS rank_score FROM ({base_sql}) base"
                query_params = (*params, page_size, page * page_size)
                order = "unit_id"
            rows = connection.execute(
                f"SELECT * FROM ({ranked_sql}) ORDER BY {order} IS NULL,{order} {direction},unit_id LIMIT ? OFFSET ?",
                query_params,
            ).fetchall()
        items = []
        for row in rows:
            text = str(row["text"] or "")
            bounded = text[:8000]
            items.append({
                "unit_id": int(row["unit_id"]),
                "uci_id": None if row["uci_id"] is None else int(row["uci_id"]),
                "unit_kind": str(row["unit_kind"] or "uce"),
                "text": bounded,
                "truncated": len(text) > len(bounded),
                "count": int(row["count"] or 0),
                "score": None if row["rank_score"] is None else float(row["rank_score"]),
                "membership_weight": None if row["membership_weight"] is None else float(row["membership_weight"]),
            })
        return {"items": items, "total": total, "page": page, "page_size": page_size, "term": term}

    def get_text(self, unit_id: int) -> dict[str, Any]:
        with closing(self._connect()) as connection:
            row = connection.execute("SELECT id,kind,uci_id,text FROM units WHERE id=?", (int(unit_id),)).fetchone()
        if row is None:
            raise ValueError("unidade não encontrada")
        text = str(row["text"] or "")
        if len(text.encode("utf-8")) > MAX_TEXT_BYTES:
            raise ValueError("texto excede o limite de 1 MiB")
        return {"unit_id": int(row["id"]), "unit_kind": str(row["kind"]),
                "uci_id": row["uci_id"], "text": text}

    def get_view(self) -> dict[str, Any] | None:
        path = self._root / "view_state.json"
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(state, dict) or state.get("graph_hash") != self._graph["graph_hash"]:
            return None
        return state

    def save_view(self, state: Mapping[str, Any]) -> bool:
        if not isinstance(state, Mapping) or state.get("schema_version") != 1:
            raise ValueError("estado visual inválido")
        if state.get("graph_hash") != self._graph["graph_hash"]:
            raise ValueError("estado pertence a outra rede")
        clean: dict[str, Any] = {"schema_version": 1, "graph_hash": self._graph["graph_hash"]}
        if "position_scale" in state:
            try:
                position_scale = float(state["position_scale"])
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("escala das posições inválida") from exc
            # 300: mapa AFC da CHD (coordenadas da AFC em unidades pequenas).
            if not math.isfinite(position_scale) or position_scale not in {20, 100, 300}:
                raise ValueError("escala das posições inválida")
            clean["position_scale"] = int(position_scale)
        camera = state.get("camera")
        if isinstance(camera, Mapping) and all(axis in camera for axis in ("x", "y")):
            pair = {axis: float(camera[axis]) for axis in ("x", "y")}
            if not all(math.isfinite(value) and abs(value) <= 1e7 for value in pair.values()):
                raise ValueError("posição da câmera inválida")
            clean["camera"] = pair
        positions = state.get("positions")
        if isinstance(positions, Mapping):
            valid: dict[str, Any] = {}
            for node_id, coords in positions.items():
                if node_id not in self._node_ids or not isinstance(coords, Mapping):
                    continue
                pair = {axis: float(coords[axis]) for axis in ("x", "y") if axis in coords}
                if len(pair) == 2 and all(math.isfinite(v) and abs(v) <= 1e7 for v in pair.values()):
                    valid[str(node_id)] = pair
            clean["positions"] = valid
        fixed = state.get("fixed")
        if isinstance(fixed, list):
            clean["fixed"] = [str(node_id) for node_id in fixed if str(node_id) in self._node_ids][:100_000]
        if "scale" in state:
            scale = float(state["scale"])
            if not math.isfinite(scale) or not 0.01 <= scale <= 100:
                raise ValueError("escala visual inválida")
            clean["scale"] = scale
        if state.get("selected_node") in self._node_ids:
            clean["selected_node"] = str(state["selected_node"])
        if state.get("community") == "all" or str(state.get("community")) in {
            str(node.get("community")) for node in self._graph["nodes"]
        }:
            clean["community"] = str(state.get("community", "all"))
        for key in ("only_neighbors", "labels", "weights"):
            if key in state:
                clean[key] = bool(state[key])
        if "font_size" in state:
            clean["font_size"] = max(10, min(32, int(state["font_size"])))
        # Mapa AFC: só os rótulos arrastados pela pessoa voltam ao reabrir.
        if isinstance(state.get("afc_layout_version"), int):
            clean["afc_layout_version"] = int(state["afc_layout_version"])
        moved = state.get("moved")
        if isinstance(moved, list):
            clean["moved"] = [str(node_id) for node_id in moved if str(node_id) in self._node_ids][:100_000]
        topic_ids = {str(node["id"]) for node in self._graph["nodes"] if node["node_type"] == "topic"}
        labels = state.get("topic_labels")
        if isinstance(labels, Mapping):
            clean["topic_labels"] = {
                str(node_id): str(label).strip()[:120]
                for node_id, label in labels.items()
                if str(node_id) in topic_ids and str(label).strip()
            }
        _atomic_write_json(self._root / "view_state.json", clean)
        return True

    def _save_path(self, filename: str, extensions: tuple[str, ...]) -> Path | None:
        if not self._dialogs or self._window is None:
            return None
        import webview

        selected = self._window.create_file_dialog(
            webview.SAVE_DIALOG,
            save_filename=filename,
            file_types=tuple(f"{ext.upper()[1:]} files (*{ext})" for ext in extensions),
        )
        if not selected:
            return None
        raw = selected[0] if isinstance(selected, (tuple, list)) else selected
        target = Path(str(raw)).expanduser().resolve()
        if target.suffix.lower() not in extensions:
            target = target.with_suffix(extensions[0])
        return target

    def export_png(self, data_url: str) -> bool:
        prefix = "data:image/png;base64,"
        if not isinstance(data_url, str) or not data_url.startswith(prefix):
            raise ValueError("imagem PNG inválida")
        encoded = data_url[len(prefix):]
        if len(encoded) > MAX_PNG_BYTES * 4 // 3 + 8:
            raise ValueError("imagem excede o limite de 25 MiB")
        content = base64.b64decode(encoded, validate=True)
        if len(content) > MAX_PNG_BYTES or not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("imagem PNG inválida ou muito grande")
        target = self._save_path("labiialex-grafo.png", (".png",))
        if target is None:
            return False
        target.write_bytes(content)
        return True

    def _export_csv(self, filename: str) -> bool:
        source = self._root / filename
        target = self._save_path(filename, (".csv",))
        if target is None:
            return False
        shutil.copyfile(source, target)
        return True

    def export_nodes_csv(self) -> bool:
        return self._export_csv("nodes.csv")

    def export_edges_csv(self) -> bool:
        return self._export_csv("edges.csv")

    def export_project(self) -> bool:
        target = self._save_path("labiialex-projeto-interativo.zip", (".zip",))
        if target is None:
            return False
        files = ("manifest.json", "graph.json", "nodes.csv", "edges.csv", "evidence.sqlite", "view_state.json")
        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for name in files:
                source = self._root / name
                if source.is_file():
                    archive.write(source, arcname=f"labiialex_explorer/{name}")
        return True

    def export_layout(self, state: Mapping[str, Any]) -> bool:
        payload = dict(state)
        payload["schema_version"] = 1
        payload["graph_hash"] = self._graph["graph_hash"]
        # Reuse the same bounds and node allowlist as the persisted view state.
        self.save_view(payload)
        payload = self.get_view() or payload
        target = self._save_path("labiialex-posicoes.json", (".json",))
        if target is None:
            return False
        _atomic_write_json(target, payload)
        return True

    def import_layout(self) -> dict[str, Any] | None:
        if not self._dialogs or self._window is None:
            return None
        import webview

        selected = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=("JSON files (*.json)",))
        if not selected:
            return None
        path = selected[0] if isinstance(selected, (tuple, list)) else selected
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or payload.get("graph_hash") != self._graph["graph_hash"]:
            raise ValueError("o arquivo de posições pertence a outra rede")
        self.save_view(payload)
        return self.get_view()

    def _representative_evidence(self) -> dict[str, list[dict[str, Any]]]:
        result: dict[str, list[dict[str, Any]]] = {}
        used = 0
        selections = [{"node_id": node["id"]} for node in self._graph["nodes"] if node["node_type"] == "topic"]
        selections.extend({"node_id": node["id"]} for node in self._graph["nodes"]
                          if node["node_type"] in {"word", "entity", "term", "metadata_category"})
        selections.extend({"source_id": edge["source"], "target_id": edge["target"]}
                          for edge in self._graph["edges"] if edge.get("edge_type") != "topic_similarity")
        for selection in selections:
            if used >= 100:
                break
            page = self.get_evidence(selection, 0, min(10, 100 - used))
            rows = page["items"]
            if rows:
                key = selection.get("node_id") or f"{selection['source_id']}→{selection['target_id']}"
                result[key] = rows
                used += len(rows)
        return result

    def open_network(self) -> bool:
        """Abre a rede tópico-termo do LDA numa segunda janela.

        Trocar a página da janela atual (``load_html``) falha no WebView2 do
        Windows; uma janela nova usa o mesmo caminho da abertura normal.
        """
        if self._window is None:
            return False
        import webview

        existing = getattr(self, "_network_window", None)
        if existing is not None:
            try:
                existing.restore()
                existing.show()
                return True
            except Exception:
                self._network_window = None
        bridge = ExplorerBridge(self._root, dialogs=self._dialogs)
        window = webview.create_window(
            f"LabiiaLex — {self._graph.get('analysis_type', 'Explorador')} · rede tópico–termo",
            **_page_source(self._root, render_explorer_html(self._graph), "_view_network.html"),
            js_api=bridge,
            width=1440,
            height=920,
            min_size=(850, 600),
            text_select=True,
            zoomable=True,
            confirm_close=False,
        )
        bridge._window = window
        self._network_window = window
        window.events.closed += lambda: setattr(self, "_network_window", None)
        return True

    def export_html(self) -> bool:
        target = self._save_path("labiialex-explorador.html", (".html",))
        if target is None:
            return False
        html = render_explorer_html(self._graph, self._representative_evidence())
        note = (
            '<p role="note" style="margin:0;padding:8px 14px;background:#fff4ce">'
            'HTML independente: contém um recorte de até 100 textos preparados para consulta. '
            'Para levar todas as evidências, salve o pacote completo pelo LabiiaLex.</p>'
        )
        html = html.replace("<body>", f"<body>{note}", 1)
        if len(html.encode("utf-8")) > 20 * 1024 * 1024:
            raise ValueError("HTML excede 20 MiB; exporte o projeto para levar todas as evidências")
        target.write_text(html, encoding="utf-8")
        return True


def _resource_directory() -> Path:
    if getattr(sys, "frozen", False):
        root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        root = Path(__file__).resolve().parents[1]
    return root / "resources" / "interactive_explorer"


def _safe_script_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def render_explorer_html(graph: Mapping[str, Any], evidence: Mapping[str, Any] | None = None) -> str:
    resources = _resource_directory()
    template = (resources / "index.html").read_text(encoding="utf-8")
    replacements = {
        "__EXPLORER_CSS__": (resources / "explorer.css").read_text(encoding="utf-8"),
        "__VIS_NETWORK_SCRIPT__": (resources / "vendor" / "vis-network.min.js").read_text(encoding="utf-8"),
        "__EXPLORER_JS__": (resources / "explorer.js").read_text(encoding="utf-8"),
        "__GRAPH_JSON__": _safe_script_json(dict(graph)),
        "__EVIDENCE_JSON__": _safe_script_json(dict(evidence or {})),
    }
    for marker, content in replacements.items():
        template = template.replace(marker, content)
    if "__GRAPH_JSON__" in template or "__VIS_NETWORK_SCRIPT__" in template:
        raise ValueError("recursos do explorador estão incompletos")
    return template


def load_intertopic_data(root: Path) -> dict[str, Any] | None:
    """Dados do mapa de distância entre tópicos do LDA, quando o pacote os traz."""
    path = Path(root) / "intertopic.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict) or payload.get("schema") != "labiialex.lda_intertopic.v1":
        return None
    if not isinstance(payload.get("topics"), list) or not isinstance(payload.get("terms"), list):
        return None
    return payload


def render_intertopic_page(data: Mapping[str, Any]) -> str:
    # Sem importar o pacote de análise: o executável do explorador é enxuto.
    template = (_resource_directory() / "intertopic.html").read_text(encoding="utf-8")
    html = template.replace("__INTERTOPIC_JSON__", _safe_script_json(dict(data)))
    html = html.replace("__CAN_OPEN_NETWORK__", "true")
    if "__INTERTOPIC_JSON__" in html:
        raise ValueError("recursos do mapa de tópicos estão incompletos")
    return html


# O WebView2 recusa HTML em memória acima de 2 MB (NavigateToString); páginas
# maiores são abertas a partir de um arquivo dentro do próprio pacote.
_INLINE_HTML_LIMIT = 1_500_000


def _page_source(root: Path, html: str, filename: str) -> dict[str, str]:
    if len(html.encode("utf-8")) <= _INLINE_HTML_LIMIT:
        return {"html": html}
    target = Path(root) / filename
    target.write_text(html, encoding="utf-8")
    return {"url": target.resolve().as_uri()}


def launch_explorer(bundle_dir: str | Path) -> None:
    try:
        import webview
    except ImportError as exc:
        raise RuntimeError("O componente de visualização interativa não está instalado.") from exc
    root, graph = validate_explorer_bundle(bundle_dir)
    bridge = ExplorerBridge(root, dialogs=True)
    intertopic = load_intertopic_data(root)
    first_page = render_intertopic_page(intertopic) if intertopic else render_explorer_html(graph)
    window = webview.create_window(
        f"LabiiaLex — {graph.get('analysis_type', 'Explorador')}",
        **_page_source(root, first_page, "_view.html"),
        js_api=bridge,
        width=1440,
        height=920,
        min_size=(850, 600),
        text_select=True,
        zoomable=True,
        confirm_close=False,
    )
    bridge._window = window
    webview.start(gui="edgechromium", debug=False, http_server=False)


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Visualizador interativo do LabiiaLex")
    parser.add_argument("bundle", help="diretório do pacote de exploração")
    args = parser.parse_args()
    launch_explorer(args.bundle)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["ExplorerBridge", "launch_explorer", "render_explorer_html", "validate_explorer_bundle"]

"""Optional CPU semantic topics, isolated from the main LabiiaLex process."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import time
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import quote
from uuid import uuid4

import numpy as np
from sklearn.cluster import MiniBatchKMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from threadpoolctl import threadpool_limits

from .interactive_explorer import build_graph_payload
from .large_corpus import atomic_write_json


MODEL_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
MODEL_ID = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MAX_RESULT_BYTES = 4 * 1024 * 1024 * 1024
MAX_RUNTIME_SECONDS = 60 * 60


def split_token_ids(token_ids: Sequence[int], *, max_sequence_length: int, special_tokens: int) -> list[list[int]]:
    """Split content token IDs into non-overlapping chunks without truncation."""
    capacity = int(max_sequence_length) - int(special_tokens)
    if capacity <= 0:
        raise ValueError("o limite do modelo não comporta os tokens especiais")
    return [list(token_ids[index:index + capacity]) for index in range(0, len(token_ids), capacity)] or [[]]


def _unit_vectorizer(texts: Sequence[str], *, min_freq: int, max_features: int):
    vectorizer = TfidfVectorizer(
        lowercase=True,
        token_pattern=r"(?u)\b[\wÀ-ÿ]{2,}\b",
        min_df=max(1, int(min_freq)),
        max_features=max(1, int(max_features)),
        sublinear_tf=True,
        norm="l2",
    )
    try:
        return vectorizer, vectorizer.fit_transform(list(texts))
    except ValueError as exc:
        if "empty vocabulary" not in str(exc) and "After pruning" not in str(exc):
            raise
        return None, None


def build_embedding_topic_payload(
    units: Sequence[Mapping[str, Any]],
    embeddings: np.ndarray,
    *,
    analysis_id: str,
    params: Mapping[str, Any],
    model_fingerprint: str,
) -> dict[str, Any]:
    """Cluster supplied vectors and produce auditable graph/membership tables."""
    vectors = np.asarray(embeddings, dtype=np.float32)
    if vectors.ndim != 2 or vectors.shape[0] != len(units) or not np.isfinite(vectors).all():
        raise ValueError("a matriz de embeddings não corresponde às unidades ou contém valores inválidos")
    k = int(params.get("k", 6))
    if not 2 <= k <= 50 or k > len(units):
        raise ValueError("K precisa estar entre 2 e 50 e não pode exceder as unidades válidas")
    if vectors.nbytes > MAX_RESULT_BYTES:
        raise MemoryError("a matriz de embeddings ultrapassaria o limite de 4 GiB")
    with threadpool_limits(limits=4):
        model = MiniBatchKMeans(
            n_clusters=k,
            random_state=int(params.get("random_state", 42)),
            n_init=int(params.get("n_init", 10)),
            batch_size=max(k, min(1024, int(params.get("batch_size", 1024)))),
            max_iter=max(10, int(params.get("max_iter", 100))),
        )
        assignments = model.fit_predict(vectors)

    texts = [str(row.get("text", "") or "") for row in units]
    vectorizer, lexical = _unit_vectorizer(
        texts, min_freq=int(params.get("min_freq", 2)),
        max_features=int(params.get("max_features", 2000)),
    )
    feature_names = vectorizer.get_feature_names_out() if vectorizer is not None else []
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    memberships: list[dict[str, Any]] = []
    rankings: list[dict[str, Any]] = []
    active_clusters = sorted(int(value) for value in np.unique(assignments))
    cluster_index = {cluster_id: index for index, cluster_id in enumerate(active_clusters)}
    centers = np.asarray(model.cluster_centers_[active_clusters], dtype=np.float64)
    center_norms = np.linalg.norm(centers, axis=1)
    normalized_centers = centers / np.maximum(center_norms[:, None], 1e-12)
    normalized_vectors = vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    unit_representativity = np.einsum(
        "ij,ij->i", normalized_vectors,
        normalized_centers[[cluster_index[int(value)] for value in assignments]],
    )
    cluster_labels: dict[int, str] = {}

    for cluster_id in active_clusters:
        rows = np.flatnonzero(assignments == cluster_id)
        top_terms: list[tuple[str, float]] = []
        if lexical is not None and len(rows):
            means = np.asarray(lexical[rows].mean(axis=0)).ravel()
            top_indices = np.argsort(-means, kind="stable")[:10]
            top_terms = [(str(feature_names[idx]), float(means[idx])) for idx in top_indices if means[idx] > 0]
        label = " / ".join(term for term, _score in top_terms[:3]) or f"Tópico {cluster_id + 1}"
        cluster_labels[cluster_id] = label
        topic_id = f"topic:embedding:{cluster_id + 1}"
        nodes.append({"id": topic_id, "label": label, "node_type": "topic",
                      "community": cluster_id + 1, "frequency_units": int(len(rows))})
        for unit_index in rows:
            memberships.append({"unit_id": int(units[int(unit_index)]["id"]), "topic_id": topic_id,
                                "weight": float(unit_representativity[int(unit_index)]), "is_primary": True})
        for rank, (term, value) in enumerate(top_terms, start=1):
            term_id = f"term:{quote(term.casefold(), safe='')}"
            if not any(node["id"] == term_id for node in nodes):
                nodes.append({"id": term_id, "label": term, "node_type": "term"})
            edges.append({"source": topic_id, "target": term_id, "weight": value,
                          "edge_type": "topic_term", "metric_name": "tfidf_explicativo"})
            rankings.append({"topic_id": topic_id, "term_id": term_id,
                             "metric": "tfidf_explicativo", "value": value, "rank": rank})

    similarities = normalized_centers @ normalized_centers.T
    for left in range(len(active_clusters)):
        for right in range(left + 1, len(active_clusters)):
            score = float(similarities[left, right])
            if score > 0:
                edges.append({"source": f"topic:embedding:{active_clusters[left] + 1}",
                              "target": f"topic:embedding:{active_clusters[right] + 1}",
                              "weight": score, "edge_type": "topic_similarity",
                              "metric_name": "cosine_centroides"})

    graph = build_graph_payload(
        nodes, edges, analysis_id=analysis_id, analysis_type="embedding_topics",
        graph_kind="embedding_topics", unit_kind=str(params.get("unit_kind", "uce")),
        provenance={
            "model_id": MODEL_ID, "model_revision": MODEL_REVISION,
            "model_fingerprint": str(model_fingerprint), "backend": "sentence-transformers/cpu",
            "embedding_dimensions": int(vectors.shape[1]),
            "clustering": "MiniBatchKMeans", "random_state": int(params.get("random_state", 42)),
            "lexical_explanation": "TF-IDF separado dos embeddings; rótulos são provisórios.",
            "unclassified_units": max(0, int(params.get("total_units", len(units))) - len(units)),
        },
    )
    return {"graph": graph, "memberships": memberships, "term_rankings": rankings,
            "assignments": assignments.astype(int).tolist(), "cluster_labels": cluster_labels,
            "n_units": len(units), "n_topics": len(active_clusters)}


def _model_fingerprint(model_dir: Path) -> str:
    files = sorted(model_dir.rglob("*.safetensors"))
    files += [path for path in (model_dir / "config.json", model_dir / "modules.json",
                                model_dir / "sentence_bert_config.json") if path.is_file()]
    if not files or not any(path.suffix == ".safetensors" for path in files):
        raise FileNotFoundError("o modelo local precisa conter pesos .safetensors")
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(model_dir).as_posix().encode("utf-8"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def _cache_key(units: Sequence[Mapping[str, Any]], fingerprint: str, params: Mapping[str, Any]) -> str:
    digest = hashlib.sha256()
    digest.update(fingerprint.encode("ascii"))
    digest.update(str(params.get("unit_kind", "uce")).encode("ascii"))
    for row in units:
        digest.update(str(int(row["id"])).encode("ascii"))
        digest.update(b"\0")
        digest.update(str(row.get("text", "")).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def _encode_units(
    units: Sequence[Mapping[str, Any]],
    model_dir: Path,
    *,
    cache_dir: Path,
    batch_size: int,
    cancel_file: Path | None,
    status_file: Path,
    deadline: float,
    encoder_factory: Callable[..., Any] | None = None,
) -> tuple[np.ndarray, str]:
    fingerprint = _model_fingerprint(model_dir)
    key = _cache_key(units, fingerprint, {"unit_kind": params.get("unit_kind", "uce")})
    cache_file = cache_dir / f"{key}.npz"
    cache_dir.mkdir(parents=True, exist_ok=True)
    if cache_file.is_file():
        with np.load(cache_file, allow_pickle=False) as cached:
            ids = cached["ids"]
            values = cached["embeddings"]
        if np.array_equal(ids, np.asarray([int(row["id"]) for row in units], dtype=np.int64)):
            return np.asarray(values, dtype=np.float32), fingerprint

    if encoder_factory is None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "Componente opcional de embeddings ausente. Instale requirements_embeddings.txt."
            ) from exc
        encoder_factory = SentenceTransformer
    model = encoder_factory(
        str(model_dir), device="cpu", local_files_only=True, trust_remote_code=False,
        model_kwargs={"use_safetensors": True},
    )
    dimension = int(model.get_sentence_embedding_dimension() or 0)
    if dimension <= 0:
        raise ValueError("não foi possível determinar a dimensão dos embeddings")
    tokenizer = model.tokenizer
    max_length = int(model.max_seq_length or 512)
    special = int(tokenizer.num_special_tokens_to_add(pair=False))
    content_capacity = max_length - special
    vectors = np.zeros((len(units), dimension), dtype=np.float32)
    if vectors.nbytes > MAX_RESULT_BYTES:
        raise MemoryError("a matriz de embeddings ultrapassaria o limite de 4 GiB")
    model.eval()
    started = time.monotonic()
    try:
        import torch
    except ImportError as exc:
        raise RuntimeError("PyTorch não está presente no componente opcional de embeddings.") from exc
    try:
        torch.set_num_threads(4)
        torch.set_num_interop_threads(4)
    except RuntimeError:
        pass
    for start in range(0, len(units), max(1, int(batch_size))):
        if cancel_file is not None and cancel_file.exists():
            raise InterruptedError("Análise de embeddings cancelada pelo usuário.")
        if time.monotonic() > deadline:
            raise TimeoutError("Análise excedeu o limite de 60 minutos.")
        chunks: list[str] = []
        owners: list[tuple[int, int]] = []
        sums = np.zeros((len(units[start:start + max(1, int(batch_size))]), dimension), dtype=np.float64)
        weights = np.zeros(len(sums), dtype=np.float64)

        def encode_pending() -> None:
            if not chunks:
                return
            encoded = np.asarray(model.encode(
                chunks, batch_size=max(1, int(batch_size)), show_progress_bar=False,
                convert_to_numpy=True, normalize_embeddings=False,
            ), dtype=np.float32)
            for chunk_vector, (owner, token_weight) in zip(encoded, owners, strict=True):
                relative = owner - start
                sums[relative] += chunk_vector * token_weight
                weights[relative] += token_weight
            chunks.clear()
            owners.clear()

        for local_index, row in enumerate(units[start:start + max(1, int(batch_size))], start=start):
            text = str(row.get("text", "") or "")
            ids = tokenizer.encode(text, add_special_tokens=False)
            pieces = split_token_ids(ids, max_sequence_length=max_length, special_tokens=special)
            for piece in pieces:
                decoded = tokenizer.decode(piece, skip_special_tokens=True, clean_up_tokenization_spaces=False)
                chunks.append(decoded)
                owners.append((local_index, max(1, len(piece))))
                if len(chunks) >= max(8, int(batch_size)):
                    encode_pending()
        encode_pending()
        local_vectors = sums / np.maximum(weights[:, None], 1.0)
        norms = np.linalg.norm(local_vectors, axis=1, keepdims=True)
        vectors[start:start + len(local_vectors)] = (local_vectors / np.maximum(norms, 1e-12)).astype(np.float32)
        atomic_write_json(status_file, {"completed": min(len(units), start + int(batch_size)), "total": len(units)})
    temporary = cache_file.with_name(cache_file.stem + ".tmp.npz")
    with temporary.open("wb") as handle:
        np.savez_compressed(handle, ids=np.asarray([int(row["id"]) for row in units], dtype=np.int64), embeddings=vectors)
    os.replace(temporary, cache_file)
    return vectors, fingerprint


def run_embedding_worker(
    input_path: str | Path,
    output_dir: str | Path,
    model_dir: str | Path,
    *,
    cancel_file: str | Path | None = None,
) -> Path:
    source = Path(input_path)
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    input_bytes = 0
    with source.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            input_bytes += len(line.encode("utf-8"))
            if input_bytes > MAX_RESULT_BYTES:
                raise MemoryError("textos de entrada excedem o limite de 4 GiB")
            if not line.strip():
                continue
            value = json.loads(line)
            if line_number == 1 and value.get("record_type") != "header":
                raise ValueError("arquivo de unidades de embeddings inválido")
            rows.append(value)
    if not rows or rows[0].get("record_type") != "header":
        raise ValueError("arquivo de unidades de embeddings inválido")
    params = dict(rows[0].get("params", {}))
    units = [row for row in rows[1:] if str(row.get("text", "")).strip()]
    k = int(params.get("k", 6))
    if k > len(units):
        raise ValueError(f"K={k} excede as {len(units)} unidades com texto")
    total_bytes = sum(len(str(row.get("text", "")).encode("utf-8")) for row in units)
    if total_bytes > MAX_RESULT_BYTES:
        raise MemoryError("textos de entrada excedem o limite de 4 GiB")
    deadline = time.monotonic() + MAX_RUNTIME_SECONDS
    fingerprint = _model_fingerprint(Path(model_dir).resolve())
    vectors, fingerprint = _encode_units(
        units, Path(model_dir).resolve(),
        cache_dir=Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "LabiiaLex" / "embedding_cache",
        batch_size=int(params.get("batch_size", 16)),
        cancel_file=Path(cancel_file).resolve() if cancel_file else None,
        status_file=target / "embedding_progress.json", deadline=deadline,
    )
    result = build_embedding_topic_payload(
        units, vectors, analysis_id=uuid4().hex, params={**params, "total_units": len(rows) - 1},
        model_fingerprint=fingerprint,
    )
    result["graph"]["unit_kind"] = str(params.get("unit_kind", "uce"))
    graph_payload = dict(result["graph"])
    graph_payload.pop("graph_hash", None)
    result["graph"]["graph_hash"] = hashlib.sha256(json.dumps(
        graph_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")).hexdigest()
    destination = target / "embedding_result.json"
    atomic_write_json(destination, result)
    rankings_path = target / "embedding_term_rankings.csv"
    with rankings_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=("topic_id", "term_id", "metric", "value", "rank"))
        writer.writeheader()
        writer.writerows(result["term_rankings"])
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="CPU worker for LabiiaLex semantic topics")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--cancel-file")
    args = parser.parse_args()
    run_embedding_worker(args.input, args.output, args.model, cancel_file=args.cancel_file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["build_embedding_topic_payload", "main", "run_embedding_worker", "split_token_ids"]

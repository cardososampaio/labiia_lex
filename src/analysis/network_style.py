"""Estilo visual compartilhado das redes textuais (sem dependências pesadas)."""

from __future__ import annotations

from typing import Any, Dict

# Estilo visual das redes no modo Gephi, como nos grafos feitos no Gephi:
# todos os termos rotulados (tamanho pela raiz do grau), rótulos escuros,
# arestas curvas, densas e coloridas pela comunidade de origem, e Label
# Adjust movendo os nós para os rótulos não se sobreporem. Fonte única
# usada pelo preset do renderizador e pelo ajuste automático da análise.
GEPHI_VISUAL_STYLE: Dict[str, Any] = {
    "curved_edges": True,
    "edge_alpha": 0.70,
    "edge_min_alpha": 0.28,
    "edge_min_width": 0.28,
    "edge_max_width": 1.35,
    "edge_curve_ratio": 0.2,
    "edge_curve_points": 20,
    "edge_use_community_color": True,
    "label_threshold": 0.0,
    "label_density": 1.0,
    "label_max_count": 450,
    "label_min_size": 2.6,
    "label_max_size": 26.0,
    "label_size_gamma": 0.5,
    "label_size_boost": 0.0,
    "label_outline_width": 0.0,
    "label_use_community_color": False,
    "label_color": "#141414",
    "label_hide_overlap": True,
    "label_overlap_target": 0.10,
    "label_bbox_expand_x": 1.04,
    "label_bbox_expand_y": 1.06,
    "label_reposition_on_overlap": False,
    "label_min_keep": 6,
    "ellipse_power": 0.65,
    "show_halos": False,
    "show_nodes": False,
    "gephi_node_reflow": True,
    "label_adjust_speed": 1.5,
    "label_adjust_iterations": 600,
    "label_adjust_margin": 2.0,
    "label_anchor_lines": False,
    "view_trim_quantile": 0.01,
    "view_pad_ratio_initial": 0.10,
    "view_pad_ratio_final": 0.06,
    "render_quality_passes": 3,
    # Tela larga, na proporção da elipse dos grafos do Gephi.
    "width": 4000,
    "height": 2100,
}


__all__ = ["GEPHI_VISUAL_STYLE"]

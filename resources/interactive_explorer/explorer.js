(() => {
  "use strict";
  const palette = ["#3274a1", "#e1812c", "#3a923a", "#c03d3e", "#9372b2", "#845b53", "#d684bd", "#7f7f7f", "#bcbd22", "#17becf"];
  const graph = INITIAL_GRAPH;
  const sourceNodes = graph.nodes || [];
  const sourceEdges = graph.edges || [];
  // Mapa AFC da CHD: termos nas coordenadas do AFC2DL, como rótulos arrastáveis.
  const isAfcMap = graph.graph_kind === "afc_map";
  // Rede textual: posições, tamanhos e cores finais da figura estática (Gephi).
  const isGephiMap = graph.graph_kind === "gephi_map";
  // Rede de expressões do Mapa Temático: bolinhas e rótulos como na figura.
  const isReadableMap = graph.graph_kind === "readable_map";
  const positionScale = isGephiMap || isReadableMap ? 1 : graph.analysis_type === "similarity" ? 20 : isAfcMap ? 300 : 100; // similitude: faixa normalizada de ~50 unidades
  const nodeById = new Map(sourceNodes.map(node => [node.id, node]));
  const nodeData = new vis.DataSet();
  const edgeData = new vis.DataSet();
  let network;
  let selectedNode = null;
  let selectedEdge = null;
  let page = 0;
  let paused = true;
  const fixedNodes = new Set();
  let savedPositions = {};
  let onlyNeighbors = false;
  let activeCommunity = "all";
  let labelFont = 16;
  let messageTimer;
  let saveTimer;
  let currentSelection = null;
  let currentRankings = [];
  const topicLabels = {};

  const byId = id => document.getElementById(id);
  const bridge = () => window.pywebview && window.pywebview.api;
  const notify = message => {
    byId("message").textContent = String(message || "");
    clearTimeout(messageTimer);
    messageTimer = setTimeout(() => { byId("message").textContent = ""; }, 4500);
  };
  const groupFor = node => String(node.community == null ? node.node_type : node.community);
  const sizeValue = (node, field) => {
    if (field === "frequency_units") return Math.max(1, Number(node.frequency_units || 1));
    return Math.max(0, Number((node.metrics || {})[field] || 0));
  };
  // Cores das classes da CHD (iguais a chart_theme.CHD_CLASS_PALETTE): classe k
  // recebe sempre a cor k, como no dendrograma e no AFC de Perfis.
  const chdPalette = ["#C0405C", "#45245E", "#966A00", "#0F5E3A", "#0E74B8", "#8A4F2A", "#00707A", "#5B6B00", "#6A3FA0", "#3E5A9C"];
  const isChd = graph.analysis_type === "chd";
  const colorFor = node => {
    if (isChd && node.node_type !== "metadata_category") {
      const classId = Math.max(1, Math.abs(Number(node.community || 1)));
      return {background: chdPalette[(classId - 1) % chdPalette.length], border: "#fff"};
    }
    if (node.node_type === "topic") return {background: palette[Math.abs(Number(node.community || 0)) % palette.length], border: "#fff"};
    if (node.node_type === "metadata_category") return {background: "#e8c84a", border: "#6c5913"};
    return {background: palette[Math.abs(Number(node.community || 0)) % palette.length], border: "#fff"};
  };
  const restorePositions = state => {
    const previousScale = [20, 100, 300].includes(Number(state.position_scale)) ? Number(state.position_scale) : 100;
    const factor = positionScale / previousScale;
    let entries = Object.entries(state.positions || {});
    if (isAfcMap) {
      // No mapa AFC só os rótulos arrastados pela pessoa são restaurados; os
      // demais seguem o posicionamento sem sobreposição. Estados salvos por
      // versões anteriores (sem a lista de arrastados) são descartados.
      movedNodes = new Set(state.afc_layout_version === AFC_LAYOUT_VERSION ? (state.moved || []) : []);
      entries = entries.filter(([id]) => movedNodes.has(id));
    }
    savedPositions = Object.fromEntries(entries.map(([id, position]) => [id, {
      x: Number(position.x) * factor, y: Number(position.y) * factor
    }]));
    return factor;
  };
  const AFC_LAYOUT_VERSION = 2;
  let movedNodes = new Set();
  // --- Mapa AFC: espelho do AFC2DL do IRaMuTeQ ---
  // Como PlotAfc2dCoul/stopoverlap no R: (1) cada eixo é esticado para
  // preencher um quadrado (o R desenha num PNG quadrado), com a mesma folga
  // de max(cex)/10; (2) os termos de maior qui2 entram primeiro; (3) quem
  // colide procura, em espiral fina, o lugar livre mais próximo, usando a
  // caixa justa do texto; (4) quem não cabe no raio máximo é omitido.
  const AFC_SIZE = 2400;          // lado do quadrado, como o PNG de 2500 px
  const AFC_FONT_RATIO = 1.75;    // fonte em relação ao controle "Fonte"
  const AFC_MAX_RADIUS = 0.07;    // raio máximo da espiral (fração do lado), como sqrt(.5) no R
  const afcFontSize = node => {
    const scale = Math.max(0.8, Number((node.metrics || {}).label_scale || 1));
    return Math.round(labelFont * AFC_FONT_RATIO * scale);
  };
  const afcProjection = (() => {
    if (!isAfcMap) return null;
    const terms = sourceNodes.filter(node => node.node_type === "term" && node.position);
    if (!terms.length) return null;
    const maxCex = Math.max(...terms.map(node => Number((node.metrics || {}).label_scale || 1)));
    const expand = values => {
      const lo = Math.min(...values), hi = Math.max(...values);
      const range = [lo + (maxCex / 10) * lo, hi + (maxCex / 10) * hi];
      return range[1] > range[0] ? range : [lo - 1, hi + 1];
    };
    const [x0, x1] = expand(terms.map(node => node.position.x));
    const [y0, y1] = expand(terms.map(node => node.position.y));
    return node => ({
      x: ((node.position.x - x0) / (x1 - x0) - 0.5) * AFC_SIZE,
      y: ((node.position.y - y0) / (y1 - y0) - 0.5) * AFC_SIZE,
      origin: {x: ((0 - x0) / (x1 - x0) - 0.5) * AFC_SIZE, y: ((0 - y0) / (y1 - y0) - 0.5) * AFC_SIZE},
    });
  })();
  let afcLayout = {positions: {}, hidden: new Set()};
  const measureCanvas = document.createElement("canvas").getContext("2d");
  const measureAfcLabel = (size, label) => {
    measureCanvas.font = `${size}px Arial`;
    const metrics = measureCanvas.measureText(label);
    // Caixa justa, como strwidth/strheight do R (sem a margem do vis-network).
    return {w: metrics.width, h: size * 0.82};
  };
  const computeAfcLayout = (candidates = sourceNodes) => {
    const positions = {};
    const hidden = new Set();
    const boxes = [];
    const overlaps = (x, y, w, h) => boxes.some(b => x < b.x + b.w && x + w > b.x && y < b.y + b.h && y + h > b.y);
    const ordered = [...candidates].filter(node => node.node_type === "term" && node.position).sort((a, b) =>
      Number((b.metrics || {}).label_scale || 0) - Number((a.metrics || {}).label_scale || 0) || a.id.localeCompare(b.id));
    const maxRadius = AFC_MAX_RADIUS * AFC_SIZE;
    for (const node of ordered) {
      const size = afcFontSize(node);
      const {w, h} = measureAfcLabel(size, node.label);
      const saved = savedPositions[node.id];
      if (saved && Number.isFinite(saved.x) && Number.isFinite(saved.y)) {
        // Rótulo arrastado pela pessoa: fica onde ela pôs e os outros desviam.
        boxes.push({x: saved.x - w / 2, y: saved.y - h / 2, w, h});
        positions[node.id] = {x: saved.x, y: saved.y};
        continue;
      }
      const start = afcProjection(node);
      let placed = false;
      // Espiral fina e determinística (no R o ângulo inicial é sorteado).
      for (let theta = 0, r = 0; r <= maxRadius; theta += 0.1, r = 2.6 * theta) {
        const x = start.x + r * Math.cos(theta);
        const y = start.y + r * Math.sin(theta);
        if (!overlaps(x - w / 2, y - h / 2, w, h)) {
          boxes.push({x: x - w / 2, y: y - h / 2, w, h});
          positions[node.id] = {x, y};
          placed = true;
          break;
        }
      }
      if (!placed) hidden.add(node.id);
    }
    afcLayout = {positions, hidden};
    const shown = ordered.length - hidden.size;
    setMessage(hidden.size ? `${shown} termos exibidos; ${hidden.size} omitidos por falta de espaço, como no AFC2DL (reduza a fonte para ver mais).` : "");
  };
  const makeAfcNode = (node, base) => {
    const rColor = (node.metadata || {}).color || colorFor(node).background;
    const auto = afcLayout.positions[node.id];
    const saved = savedPositions[node.id];
    const placement = saved && Number.isFinite(saved.x) ? {} : auto ? {x: auto.x, y: auto.y} : {};
    const hidden = !saved && afcLayout.hidden.has(node.id);
    return {...base, ...placement, hidden, shape: "text", value: undefined, margin: 1,
      font: {size: afcFontSize(node), face: "Arial", color: rColor}};
  };
  const makeNode = node => {
    const position = node.position || {};
    const base = makeBaseNode(node, position);
    if (isGephiMap) return makeGephiNode(node, base);
    if (isReadableMap) return makeReadableNode(node, base);
    return isAfcMap ? makeAfcNode(node, base) : base;
  };
  const makeBaseNode = (node, position) => {
    return {
      id: node.id, label: byId("labels").checked ? (topicLabels[node.id] || node.label) : "", group: groupFor(node),
      value: sizeValue(node, byId("size-metric").value),
      color: colorFor(node), shape: node.node_type === "topic" ? "box" : node.node_type === "metadata_category" ? "diamond" : "dot",
      x: Number.isFinite((savedPositions[node.id] || {}).x) ? savedPositions[node.id].x : Number.isFinite(position.x) ? position.x * positionScale : undefined,
      y: Number.isFinite((savedPositions[node.id] || {}).y) ? savedPositions[node.id].y : Number.isFinite(position.y) ? position.y * positionScale : undefined,
      fixed: fixedNodes.has(node.id) ? {x: true, y: true} : undefined,
      font: {size: labelFont, face: "Segoe UI", color: "#202733"},
      title: ""
    };
  };
  const meta = node => (node && node.metadata) || {};
  const makeGephiNode = (node, base) => {
    const m = meta(node);
    const size = Math.max(4, Number(m.font || 0) * labelFont / 16);
    return {...base, shape: "text", value: undefined, margin: 1, hidden: m.hidden === "1",
      font: {size, face: "Segoe UI", color: "#141414"}};
  };
  const makeReadableNode = (node, base) => {
    const m = meta(node);
    const radius = Math.max(2, Number(m.radius || 6));
    const size = Math.max(4, Number(m.font || 0) * labelFont / 16);
    const color = m.color || colorFor(node).background;
    return {...base, shape: "dot", size: radius, value: undefined, borderWidth: 1,
      color: {background: color, border: "#FFFFFF", highlight: {background: color, border: "#26313F"}},
      // Rótulo acima da bolinha, como na figura estática.
      font: {size, face: "Segoe UI", color: "#26313F", strokeWidth: 3, strokeColor: "#FFFFFF",
        vadjust: -(2 * radius + size * 1.25)},
      label: Number(m.font || 0) > 0 && byId("labels").checked ? node.label : ""};
  };
  const readableMaxWeight = Math.max(1e-9, ...sourceEdges.map(edge => Number(edge.display_weight || 0)));
  const makeReadableEdge = edge => {
    const weight = Math.max(0, Math.min(1, Number(edge.display_weight || 0) / readableMaxWeight));
    return {id: edge.id, from: edge.source, to: edge.target, title: "",
      label: byId("weights").checked ? String(edge.raw_weight) : "",
      width: (0.35 + 1.7 * weight) * 3, color: {color: "#A8B3C2", opacity: 0.55}, smooth: false};
  };
  const makeGephiEdge = edge => {
    const source = meta(nodeById.get(edge.source));
    const weight = Math.max(0, Math.min(1, Number(edge.display_weight || 0) / gephiMaxWeight));
    return {id: edge.id, from: edge.source, to: edge.target, title: "",
      label: byId("weights").checked ? String(edge.raw_weight) : "",
      width: 0.3 + 1.1 * Math.sqrt(weight),
      color: {color: source.color || "#8b99aa", opacity: 0.28 + 0.42 * Math.pow(weight, 0.7)},
      smooth: {type: "curvedCW", roundness: 0.2}};
  };
  const gephiMaxWeight = Math.max(1e-9, ...sourceEdges.map(edge => Number(edge.display_weight || 0)));
  const makeEdge = edge => isGephiMap ? makeGephiEdge(edge) : isReadableMap ? makeReadableEdge(edge) : ({
    id: edge.id, from: edge.source, to: edge.target,
    value: Number(edge.display_weight || 0),
    label: byId("weights").checked ? String(edge.raw_weight) : "",
    title: "", color: {color: "#8b99aa", opacity: 0.48},
    smooth: {type: "continuous"}
  });
  const setMessage = text => { byId("evidence-count").textContent = String(text || ""); };

  for (let index = 0; index < sourceEdges.length; index++) if (!sourceEdges[index].id) sourceEdges[index].id = `edge:${index}`;

  const communities = [...new Set(sourceNodes.map(groupFor))].sort((a, b) => a.localeCompare(b, "pt-BR"));
  for (const group of communities) {
    const option = document.createElement("option"); option.value = group; option.textContent = group;
    byId("community").append(option);
  }
  for (const node of sourceNodes) {
    const option = document.createElement("option"); option.value = node.label; option.dataset.nodeId = node.id;
    byId("node-options").append(option);
  }

  network = new vis.Network(byId("network"), {nodes: nodeData, edges: edgeData}, {
    autoResize: true,
    interaction: {hover: true, multiselect: false, navigationButtons: false, keyboard: {enabled: true}},
    physics: {enabled: false, solver: "forceAtlas2Based", forceAtlas2Based: {
      gravitationalConstant: -270, centralGravity: 0.05, springLength: 38,
      springConstant: 0.4, damping: 0.4, avoidOverlap: 0
    }, stabilization: {enabled: true, iterations: 1000, updateInterval: 100}},
    nodes: {borderWidth: 1.5, scaling: {min: 8, max: 38, label: {enabled: false}}, font: {size: labelFont}},
    edges: {width: 1.2, scaling: {min: 1, max: 8}, arrows: {to: {enabled: false}}},
    groups: {topic: {shape: "box"}, metadata_category: {shape: "diamond"}}
  });
  const updateZoomLevel = () => { byId("zoom-level").textContent = `${Math.round(network.getScale() * 100)}%`; };
  const zoomBy = factor => {
    network.moveTo({
      position: network.getViewPosition(),
      scale: Math.max(0.05, Math.min(4, network.getScale() * factor)),
      animation: {duration: 160}
    });
    updateZoomLevel();
  };
  const fitInitialView = () => { network.fit({animation: false}); updateZoomLevel(); };
  let initialFitPending = true;
  const fitInitialViewIfReady = () => {
    if (!initialFitPending) return;
    const ids = nodeData.getIds();
    const host = byId("network");
    // Nós ocultos (rótulos omitidos no AFC e na rede Gephi) não entram em
    // getPositions(): exigir a contagem igual deixava esta checagem rodando
    // em todo quadro desenhado, sem nunca enquadrar.
    if (!ids.length || !host.clientWidth || !host.clientHeight) return;
    initialFitPending = false;
    fitInitialView();
  };
  network.on("afterDrawing", fitInitialViewIfReady);
  if (isAfcMap) {
    // Eixos tracejados em zero, como no AFC2DL do IRaMuTeQ.
    network.on("beforeDrawing", ctx => {
      const extent = 1e6;
      ctx.save();
      ctx.setLineDash([8, 6]);
      ctx.strokeStyle = "#444";
      ctx.lineWidth = 1 / Math.max(network.getScale(), 0.05);
      ctx.beginPath();
      const o = afcProjection ? afcProjection({position: {x: 0, y: 0}}).origin : {x: 0, y: 0};
      ctx.moveTo(-extent, o.y); ctx.lineTo(extent, o.y);
      ctx.moveTo(o.x, -extent); ctx.lineTo(o.x, extent);
      ctx.stroke();
      ctx.restore();
    });
  }
  byId("graph-count").textContent = `${sourceNodes.length} nós e ${sourceEdges.length} ligações`;

  const filteredIds = () => {
    let rows = sourceNodes.filter(node => activeCommunity === "all" || groupFor(node) === activeCommunity);
    if (onlyNeighbors && selectedNode) {
      const related = new Set([selectedNode]);
      for (const edge of sourceEdges) {
        if (edge.source === selectedNode) related.add(edge.target);
        if (edge.target === selectedNode) related.add(edge.source);
      }
      rows = rows.filter(node => related.has(node.id));
    }
    const topicIds = new Set(rows.filter(node => node.node_type === "topic").map(node => node.id));
    rows.sort((a, b) => (a.node_type === "topic" ? -1 : b.node_type === "topic" ? 1 :
      sizeValue(b, byId("size-metric").value) - sizeValue(a, byId("size-metric").value) || a.id.localeCompare(b.id)));
    if (rows.length > 500) {
      const included = new Set([...rows.filter(node => topicIds.has(node.id)), ...rows.filter(node => !topicIds.has(node.id)).slice(0, Math.max(0, 500 - topicIds.size))].map(node => node.id));
      rows = rows.filter(node => included.has(node.id));
    }
    return new Set(rows.map(node => node.id));
  };
  const redraw = () => {
    const visible = filteredIds();
    // No mapa AFC as classes não aparecem como caixas (como no AFC2DL).
    const rows = sourceNodes.filter(node => visible.has(node.id) && !(isAfcMap && node.node_type === "topic"));
    const edges = sourceEdges.filter(edge => visible.has(edge.source) && visible.has(edge.target)).slice(0, isGephiMap ? 12000 : 5000);
    nodeData.clear(); edgeData.clear();
    if (isAfcMap) afcLayout = {positions: {}, hidden: new Set()};
    nodeData.add(rows.map(makeNode)); edgeData.add(edges.map(makeEdge));
    if (isAfcMap) {
      // Mede os rótulos já criados e só então os afasta sem sobreposição.
      computeAfcLayout(rows);
      nodeData.update(rows.map(makeNode));
    }
    byId("graph-count").textContent = `${sourceNodes.length} nós / ${sourceEdges.length} ligações · ${rows.length} / ${edges.length} visíveis`;
    if (selectedNode && !visible.has(selectedNode)) clearSelection();
  };
  const clearSelection = () => {
    selectedNode = null; selectedEdge = null;
    currentSelection = null; currentRankings = [];
    byId("fix").disabled = true; byId("fix").textContent = "Fixar selecionado";
    byId("edit-topic").hidden = true; byId("topic-editor").hidden = true;
    byId("ranking-control").hidden = true; byId("ranking-values").replaceChildren();
    setEvidenceOrder(false);
    byId("detail-title").textContent = "Selecione um nó ou uma ligação";
    byId("detail-metrics").replaceChildren(); byId("evidence-list").replaceChildren(); setMessage("");
  };
  const safeText = value => String(value == null ? "" : value);
  const findSpans = (text, needle) => {
    if (!needle) return [];
    const tokens = /[\p{L}\p{N}_]+/gu, wanted = needle.toLocaleLowerCase("pt-BR"), spans = [];
    let match;
    while ((match = tokens.exec(text)) !== null) {
      if (match[0].toLocaleLowerCase("pt-BR") === wanted) {
        spans.push([Array.from(text.slice(0, match.index)).length, Array.from(text.slice(0, match.index + match[0].length)).length]);
      }
    }
    return spans;
  };
  const appendHighlighted = (element, text, needle) => {
    const chars = Array.from(text), spans = findSpans(text, needle);
    let offset = 0;
    for (const [start, end] of spans) {
      if (start > offset) element.append(document.createTextNode(chars.slice(offset, start).join("")));
      const mark = document.createElement("mark"); mark.textContent = chars.slice(start, end).join(""); element.append(mark); offset = end;
    }
    if (offset < chars.length) element.append(document.createTextNode(chars.slice(offset).join("")));
  };
  const setEvidenceOrder = enabled => {
    const selector = byId("evidence-score");
    for (const option of selector.options) option.disabled = option.value !== "id" && !enabled;
    if (!enabled) selector.value = "id";
  };
  const updateScoreDefinition = () => {
    const metric = ({representatividade: "N-Simi", relevancia: "N-TF-IDF", especificidade: "Especificidade"})[byId("evidence-score").value];
    byId("score-definition").textContent = graph.provenance?.interactive_scores?.[metric] || "Ordene pelo identificador; rankings calculados por tópico aparecem quando um tópico está selecionado.";
  };
  const renderEvidence = async (selection, reset) => {
    if (reset) { page = 0; byId("evidence-list").replaceChildren(); }
    currentSelection = selection;
    const api = bridge();
    let result;
    try {
      if (api) result = await api.get_evidence(selection, page, 50, byId("evidence-score").value, true);
      else {
        const key = selection.node_id || `${selection.source_id || ""}→${selection.target_id || ""}`;
        const fallback = EMBEDDED_EVIDENCE[key] || [];
        result = {items: fallback.slice(page * 50, (page + 1) * 50), total: fallback.length, page, page_size: 50};
      }
    } catch (error) { notify("Não foi possível consultar os textos de apoio."); return; }
    const list = byId("evidence-list");
    for (const row of result.items || []) {
      const item = document.createElement("li"), text = document.createElement("span");
      text.appendHighlighted = undefined;
      appendHighlighted(text, safeText(row.text), selection.term || result.term || topicLabels[selection.node_id] || nodeById.get(selection.node_id)?.label || "");
      item.append(text);
      const source = document.createElement("small");
      source.textContent = ` · ${row.unit_kind === "uci" ? "UCI" : "UCE"} ${row.unit_id}${row.uci_id == null || row.unit_kind === "uci" ? "" : ` / UCI ${row.uci_id}`}${row.score == null ? "" : ` · ${byId("evidence-score").selectedOptions[0]?.textContent.split(" (")[0]} ${Number(row.score).toLocaleString("pt-BR", {maximumFractionDigits: 4})}`}${row.membership_weight == null ? "" : ` · peso nativo ${Number(row.membership_weight).toLocaleString("pt-BR", {maximumFractionDigits: 4})}`}`;
      item.append(source); list.append(item);
      const fullText = document.createElement("button"); fullText.type = "button"; fullText.textContent = "Abrir texto completo";
      fullText.addEventListener("click", async () => {
        try {
          const full = await api.get_text(row.unit_id);
          byId("full-text-title").textContent = `${full.unit_kind.toUpperCase()} ${full.unit_id}`;
          byId("full-text-content").textContent = full.text;
          byId("full-text-dialog").showModal();
        } catch (_) { notify("O texto excede 1 MiB ou não está disponível."); }
      });
      if (api) item.append(fullText);
    }
    byId("evidence-count").textContent = `${result.total} unidade(s) com evidência · página ${page + 1}`;
    byId("more").hidden = (page + 1) * 50 >= result.total;
  };
  const showNode = async nodeId => {
    const node = nodeById.get(nodeId); if (!node) return;
    selectedNode = nodeId; selectedEdge = null; page = 0;
    byId("fix").disabled = false; byId("fix").textContent = fixedNodes.has(nodeId) ? "Soltar selecionado" : "Fixar selecionado";
    byId("detail-title").textContent = `${topicLabels[nodeId] || node.label} · ${node.node_type}`;
    const metrics = byId("detail-metrics"); metrics.replaceChildren();
    let detail = node;
    const api = bridge();
    if (api) { try { detail = await api.get_node(nodeId); } catch (_) { /* use graph snapshot */ } }
    const rows = [["Frequência (unidades)", detail.frequency_units], ["Frequência (ocorrências)", detail.frequency_occurrences],
      ["Comunidade", detail.community], ...Object.entries(detail.metrics || {})];
    if (node.node_type === "metadata_category") {
      rows.push(["Variável", node.metadata?.variable], ["Categoria", node.metadata?.value]);
    }
    for (const [label, value] of rows) {
      if (value == null) continue;
      const key = document.createElement("span"), val = document.createElement("strong");
      key.textContent = safeText(label); val.textContent = typeof value === "number" ? value.toLocaleString("pt-BR") : safeText(value);
      metrics.append(key, val);
    }
    currentRankings = detail.term_rankings || [];
    const rankingMetrics = [...new Set(currentRankings.map(row => row.metric))];
    byId("ranking-control").hidden = rankingMetrics.length === 0;
    const selector = byId("ranking-metric"); selector.replaceChildren();
    for (const metric of rankingMetrics) { const option = document.createElement("option"); option.value = metric; option.textContent = metric; selector.append(option); }
    renderRankings();
    const isTopic = node.node_type === "topic";
    setEvidenceOrder(isTopic);
    updateScoreDefinition();
    byId("edit-topic").hidden = !isTopic;
    byId("topic-editor").hidden = true;
    byId("topic-label").value = topicLabels[nodeId] || node.label;
    await renderEvidence({node_id: nodeId}, true);
  };
  const renderRankings = () => {
    const host = byId("ranking-values"); host.replaceChildren();
    const metric = byId("ranking-metric").value;
    for (const ranking of currentRankings.filter(row => row.metric === metric).slice(0, 30)) {
      const row = document.createElement("span"), value = document.createElement("strong");
      row.textContent = `${ranking.rank} · ${nodeById.get(ranking.term_id)?.label || ranking.term_id}`;
      value.textContent = Number(ranking.value).toLocaleString("pt-BR", {maximumFractionDigits: 4});
      host.append(row, value);
    }
  };
  const saveView = async () => {
    const api = bridge(); if (!api) return;
    const state = {schema_version: 1, graph_hash: graph.graph_hash, position_scale: positionScale, camera: network.getViewPosition(), scale: network.getScale(),
      positions: network.getPositions(), fixed: [...fixedNodes], selected_node: selectedNode,
      community: activeCommunity, only_neighbors: onlyNeighbors, labels: byId("labels").checked,
      weights: byId("weights").checked, font_size: labelFont, topic_labels: topicLabels,
      afc_layout_version: AFC_LAYOUT_VERSION, moved: [...movedNodes]};
    try { await api.save_view(state); } catch (_) { notify("Não foi possível salvar o estado visual."); }
  };
  const scheduleSaveView = () => { clearTimeout(saveTimer); saveTimer = setTimeout(saveView, 500); };
  const centerNode = () => {
    const value = byId("search").value.trim().toLocaleLowerCase("pt-BR");
    const option = [...byId("node-options").options].find(item => item.value.toLocaleLowerCase("pt-BR") === value);
    const node = option ? nodeById.get(option.dataset.nodeId) : sourceNodes.find(item => item.label.toLocaleLowerCase("pt-BR").includes(value));
    if (!node) return notify("Nó não encontrado.");
    onlyNeighbors = true; byId("neighbors").checked = true; redraw(); network.focus(node.id, {scale: 1.2, animation: {duration: 350}}); network.selectNodes([node.id]); showNode(node.id);
  };

  network.on("click", params => {
    if (params.nodes && params.nodes.length) { showNode(params.nodes[0]); return; }
    if (params.edges && params.edges.length) {
      const edge = sourceEdges.find(item => item.id === params.edges[0]);
      if (edge) {
        selectedEdge = edge.id; selectedNode = null; page = 0;
        byId("detail-title").textContent = `${nodeById.get(edge.source).label} ↔ ${nodeById.get(edge.target).label}`;
        byId("detail-metrics").replaceChildren();
        const value = document.createElement("span"); value.textContent = `${edge.metric_name}: ${Number(edge.raw_weight).toLocaleString("pt-BR", {maximumFractionDigits: 4})}`; byId("detail-metrics").append(value);
        for (const [key, entry] of Object.entries(edge.details || {})) {
          const label = document.createElement("span"), datum = document.createElement("strong");
          label.textContent = safeText(key.replaceAll("_", " ")); datum.textContent = typeof entry === "number" ? entry.toLocaleString("pt-BR", {maximumFractionDigits: 5}) : safeText(entry);
          byId("detail-metrics").append(label, datum);
        }
        byId("edit-topic").hidden = true; byId("topic-editor").hidden = true;
        byId("ranking-control").hidden = true; byId("ranking-values").replaceChildren();
        setEvidenceOrder(["topic_term", "topic_category"].includes(edge.edge_type));
        updateScoreDefinition();
        if (edge.edge_type === "topic_similarity") {
          byId("evidence-list").replaceChildren(); byId("evidence-count").textContent = "Semelhança entre perfis de tópicos; esta ligação não representa coocorrência textual.";
          currentSelection = null;
        } else {
          renderEvidence({source_id: edge.source, target_id: edge.target}, true);
        }
      }
      return;
    }
    clearSelection();
  });
  network.on("dragEnd", params => {
    if (isAfcMap && params && params.nodes && params.nodes.length) {
      const moved = network.getPositions(params.nodes);
      for (const id of params.nodes) { movedNodes.add(id); savedPositions[id] = moved[id]; }
    }
    scheduleSaveView();
  });
  network.on("zoom", () => { updateZoomLevel(); scheduleSaveView(); });
  network.on("animationFinished", updateZoomLevel);
  network.once("stabilizationIterationsDone", () => { network.stopSimulation(); paused = true; byId("pause").textContent = "Iniciar movimento"; });
  byId("find").addEventListener("click", centerNode);
  byId("search").addEventListener("keydown", event => { if (event.key === "Enter") centerNode(); });
  byId("fit").addEventListener("click", () => { network.fit({animation: {duration: 350}}); updateZoomLevel(); });
  byId("zoom-in").addEventListener("click", () => zoomBy(1.25));
  byId("zoom-out").addEventListener("click", () => zoomBy(0.8));
  updateZoomLevel();
  byId("pause").addEventListener("click", () => {
    paused = !paused; network.setOptions({physics: {enabled: !paused}});
    byId("pause").textContent = paused ? "Iniciar movimento" : "Pausar movimento";
  });
  byId("fix").addEventListener("click", () => {
    if (!selectedNode) return;
    const shouldFix = !fixedNodes.has(selectedNode);
    const position = network.getPositions([selectedNode])[selectedNode];
    if (shouldFix) fixedNodes.add(selectedNode); else fixedNodes.delete(selectedNode);
    nodeData.update({id: selectedNode, fixed: shouldFix ? {x: true, y: true} : {x: false, y: false}, x: position.x, y: position.y});
    byId("fix").textContent = shouldFix ? "Soltar selecionado" : "Fixar selecionado"; saveView();
  });
  byId("reorganize").addEventListener("click", () => {
    const updates = network.getPositions();
    nodeData.forEach(node => { if (!(node.fixed && node.fixed.x && node.fixed.y)) nodeData.update({id: node.id, x: undefined, y: undefined}); });
    network.setOptions({physics: {enabled: true, solver: "forceAtlas2Based", stabilization: {iterations: 700}}});
    paused = false; byId("pause").textContent = "Pausar movimento"; notify(`${Object.keys(updates).length} nós reorganizados.`);
  });
  byId("fullscreen").addEventListener("click", async () => {
    if (!document.fullscreenElement) await document.documentElement.requestFullscreen(); else await document.exitFullscreen();
  });
  byId("community").addEventListener("change", event => { activeCommunity = event.target.value; redraw(); });
  byId("neighbors").addEventListener("change", event => { onlyNeighbors = event.target.checked; redraw(); });
  byId("size-metric").addEventListener("change", redraw);
  byId("labels").addEventListener("change", () => { redraw(); scheduleSaveView(); });
  byId("weights").addEventListener("change", redraw);
  byId("font-size").addEventListener("input", event => { labelFont = Number(event.target.value); if (isAfcMap || isGephiMap || isReadableMap) { redraw(); scheduleSaveView(); return; } nodeData.forEach(node => nodeData.update({id: node.id, font: {size: labelFont}})); scheduleSaveView(); });
  byId("separation").addEventListener("input", event => network.setOptions({physics: {forceAtlas2Based: {avoidOverlap: Number(event.target.value) / 100}}}));
  byId("gravity").addEventListener("input", event => network.setOptions({physics: {forceAtlas2Based: {gravitationalConstant: Number(event.target.value)}}}));
  byId("center-gravity").addEventListener("input", event => network.setOptions({physics: {forceAtlas2Based: {centralGravity: Number(event.target.value) / 100}}}));
  byId("spring-length").addEventListener("input", event => network.setOptions({physics: {forceAtlas2Based: {springLength: Number(event.target.value)}}}));
  byId("spring-strength").addEventListener("input", event => network.setOptions({physics: {forceAtlas2Based: {springConstant: Number(event.target.value) / 100}}}));
  byId("more").addEventListener("click", () => { if (currentSelection) { page++; renderEvidence(currentSelection, false); } });
  byId("evidence-score").addEventListener("change", () => { updateScoreDefinition(); if (currentSelection) renderEvidence(currentSelection, true); });
  byId("ranking-metric").addEventListener("change", renderRankings);
  byId("edit-topic").addEventListener("click", () => { byId("topic-editor").hidden = false; byId("topic-label").focus(); });
  byId("save-topic-label").addEventListener("click", () => {
    const value = byId("topic-label").value.trim().slice(0, 120);
    if (!selectedNode || nodeById.get(selectedNode)?.node_type !== "topic" || !value) return;
    topicLabels[selectedNode] = value; redraw(); byId("detail-title").textContent = `${value} · topic`;
    byId("topic-editor").hidden = true; scheduleSaveView();
  });
  byId("close-full-text").addEventListener("click", () => byId("full-text-dialog").close());
  byId("save-png").addEventListener("click", async () => {
    const api = bridge(); if (!api) return notify("Salve a imagem pelo menu de impressão do navegador.");
    try { await api.export_png(network.canvas.frame.canvas.toDataURL("image/png")); notify("Imagem salva."); } catch (_) { notify("Falha ao salvar a imagem."); }
  });
  byId("save-layout").addEventListener("click", async () => { const api = bridge(); if (api) await api.export_layout(await saveViewPayload()); });
  byId("export-nodes").addEventListener("click", async () => { const api = bridge(); if (api) await api.export_nodes_csv(); else notify("Exportação CSV exige o aplicativo."); });
  byId("export-edges").addEventListener("click", async () => { const api = bridge(); if (api) await api.export_edges_csv(); else notify("Exportação CSV exige o aplicativo."); });
  byId("export-project").addEventListener("click", async () => { const api = bridge(); if (api) await api.export_project(); else notify("Salvar o pacote completo exige o aplicativo."); });
  byId("load-layout").addEventListener("click", async () => {
    const api = bridge(); if (!api) return notify("Importação de posições exige o aplicativo.");
    try {
      const state = await api.import_layout(); if (!state) return;
      const positionFactor = restorePositions(state); fixedNodes.clear();
      for (const id of state.fixed || []) if (nodeById.has(id)) fixedNodes.add(id);
      redraw();
      const camera = state.camera || state.view;
      if (camera && Number.isFinite(camera.x) && Number.isFinite(camera.y)) network.moveTo({
        position: {x: camera.x * positionFactor, y: camera.y * positionFactor},
        scale: (state.scale || 1) / positionFactor, animation: false
      });
      updateZoomLevel();
      saveView(); notify("Posições importadas.");
    } catch (_) { notify("Arquivo de posições inválido ou incompatível."); }
  });
  byId("save-html").addEventListener("click", async () => { const api = bridge(); if (api) await api.export_html(); else notify("O HTML exportado mantém a rede e as evidências incluídas."); });
  async function saveViewPayload() { return {schema_version: 1, graph_hash: graph.graph_hash, position_scale: positionScale, positions: network.getPositions(), camera: network.getViewPosition(), fixed: [...fixedNodes], scale: network.getScale(), selected_node: selectedNode, topic_labels: topicLabels}; }

  if (bridge()) {
    window.addEventListener("pywebviewready", async () => {
      try {
        const state = await bridge().get_view();
        if (state && state.graph_hash === graph.graph_hash) {
          Object.assign(topicLabels, state.topic_labels || {});
          activeCommunity = state.community || "all"; onlyNeighbors = Boolean(state.only_neighbors); labelFont = Number(state.font_size || 16);
          restorePositions(state);
          for (const id of state.fixed || []) if (nodeById.has(id)) fixedNodes.add(id);
          byId("community").value = communities.includes(activeCommunity) ? activeCommunity : "all";
          byId("neighbors").checked = onlyNeighbors; byId("labels").checked = state.labels !== false; byId("weights").checked = Boolean(state.weights);
          byId("font-size").value = String(labelFont);
          initialFitPending = true;
          redraw();
          if (state.positions) { network.setOptions({physics: {enabled: false}}); paused = true; }
          if (state.selected_node && nodeById.has(state.selected_node)) { selectedNode = state.selected_node; network.selectNodes([selectedNode]); showNode(selectedNode); }
        }
      } catch (_) { /* primeira abertura sem estado salvo */ }
    });
  }
  redraw();
})();

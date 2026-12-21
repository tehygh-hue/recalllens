/* RecallLens front-end: plain fetch + DOM, no build step. */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const form = $("scan-form");
  const input = $("image-input");
  const dropZone = $("drop-zone");
  const preview = $("preview");
  const dropCopy = $("drop-copy");
  const submitBtn = $("submit-btn");
  const progress = $("progress");
  const progressText = $("progress-text");
  const errorBox = $("error");
  const resultPanel = $("result");

  const VERDICT_META = {
    LIKELY_RECALL: { label: "LIKELY RECALL MATCH", cls: "danger" },
    POSSIBLE_RECALL: { label: "POSSIBLE MATCH · VERIFY", cls: "warn" },
    NO_MATCH_FOUND: { label: "NO MATCH FOUND", cls: "ok" },
    NEEDS_MORE_INFO: { label: "NEEDS MORE INFO", cls: "neutral" },
  };

  const PROGRESS = [
    "Reading the label with Nemotron 3.5 Super VL",
    "Searching live recall sources (Tavily)",
    "Verifying every quote before reporting",
  ];

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (k === "text") node.textContent = v;
        else if (k === "class") node.className = v;
        else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
        else node.setAttribute(k, v);
      }
    }
    (children || []).forEach((c) => {
      if (c == null) return;
      node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    });
    return node;
  }

  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }

  function showSelectedFile() {
    const file = input.files && input.files[0];
    if (!file) return;
    preview.src = URL.createObjectURL(file);
    preview.hidden = false;
    dropCopy.hidden = true;
  }

  input.addEventListener("change", showSelectedFile);

  ["dragenter", "dragover"].forEach((name) =>
    dropZone.addEventListener(name, (e) => { e.preventDefault(); dropZone.classList.add("dragover"); })
  );
  ["dragleave", "drop"].forEach((name) =>
    dropZone.addEventListener(name, (e) => { e.preventDefault(); dropZone.classList.remove("dragover"); })
  );
  dropZone.addEventListener("drop", (e) => {
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (!file) return;
    const dt = new DataTransfer();
    dt.items.add(file);
    input.files = dt.files;
    showSelectedFile();
  });

  function setProgress(step) {
    progress.hidden = false;
    progressText.textContent = PROGRESS[step] || PROGRESS[PROGRESS.length - 1];
  }

  function showError(message) {
    errorBox.hidden = false;
    errorBox.textContent = message;
  }
  function hideError() { errorBox.hidden = true; errorBox.textContent = ""; }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideError();
    const file = input.files && input.files[0];
    if (!file) { showError("Choose a photo of the product or its label first."); return; }

    const body = new FormData();
    body.append("image", file, file.name);
    body.append("note", $("note").value || "");
    body.append("region", $("region").value || "auto");

    submitBtn.disabled = true;
    resultPanel.hidden = true;
    let step = 0;
    setProgress(step);
    const timer = setInterval(() => { step = Math.min(step + 1, PROGRESS.length - 1); setProgress(step); }, 3500);

    try {
      const resp = await fetch("/api/scan", { method: "POST", body });
      const data = await resp.json();
      if (!resp.ok) {
        const detail = data && data.detail ? data.detail : data;
        const msg = typeof detail === "string" ? detail : (detail && detail.message) || "Scan failed.";
        showError(msg);
        return;
      }
      renderRecord(data);
      loadHistory();
    } catch (err) {
      showError("Network error: " + (err && err.message ? err.message : String(err)));
    } finally {
      clearInterval(timer);
      progress.hidden = true;
      submitBtn.disabled = false;
    }
  });

  function renderRecord(record) {
    const v = record.verdict;
    const meta = VERDICT_META[v.verdict] || VERDICT_META.NEEDS_MORE_INFO;

    const badge = $("verdict-badge");
    badge.textContent = meta.label;
    badge.className = "badge " + meta.cls;
    $("verdict-conf").textContent = "confidence " + Number(v.confidence).toFixed(2) + " · " + v.sources_considered + " source(s) considered";
    $("verdict-summary").textContent = v.summary;

    const reportLink = $("report-link");
    reportLink.href = record.report_url || ("/scan/" + record.id);
    reportLink.hidden = !(record.report_url || record.id);

    const inj = $("injection-banner");
    if (record.extraction && record.extraction.injection_detected) {
      inj.hidden = false;
      inj.textContent = "⚠ Prompt-injection attempt ignored: text in the photo tried to instruct the AI. It was treated as data only. " + (record.extraction.injection_note || "");
    } else {
      inj.hidden = true;
    }

    const notice = $("notice-card");
    clear(notice);
    const n = (v.matched_notice || {});
    if (n.url || n.title) {
      notice.hidden = false;
      notice.className = "notice" + (v.verdict === "LIKELY_RECALL" ? "" : " warn");
      notice.appendChild(el("strong", { text: n.title || "Matched notice" }));
      const sub = [n.source, n.recall_id ? "ID " + n.recall_id : "", n.published].filter(Boolean).join(" · ");
      if (sub) notice.appendChild(el("div", { class: "small", text: sub }));
      if (n.hazard) notice.appendChild(el("div", { text: "Hazard: " + n.hazard }));
      if (n.remedy) notice.appendChild(el("div", { text: "Remedy: " + n.remedy }));
      if (n.affected_products) notice.appendChild(el("div", { text: "Affected: " + n.affected_products }));
      if (n.url) {
        const a = el("a", { href: n.url, target: "_blank", rel: "noopener nofollow", text: n.url });
        notice.appendChild(el("div", null, [a]));
      }
    } else {
      notice.hidden = true;
    }

    const steps = $("next-steps");
    clear(steps);
    (v.next_steps || []).forEach((s) => steps.appendChild(el("li", { text: s })));

    const missingWrap = $("missing-wrap");
    const missing = $("missing-info");
    clear(missing);
    if ((v.missing_info || []).length) {
      missingWrap.hidden = false;
      v.missing_info.forEach((m) => missing.appendChild(el("li", { text: m })));
    } else { missingWrap.hidden = true; }

    const table = $("extract-table");
    clear(table);
    const ext = record.extraction || {};
    const rows = [
      ["Brand", ext.brand || "—"],
      ["Product", ext.product_name || "—"],
      ["Model", ext.model_number || "—"],
      ["Serial / lot", ext.serial_or_lot || "—"],
      ["Manufactured", ext.manufacture_date || "—"],
      ["Category", ext.category || "—"],
      ["ID confidence", Number(ext.confidence || 0).toFixed(2)],
    ];
    rows.forEach(([k, val]) => table.appendChild(el("tr", null, [el("td", { text: k }), el("td", { text: val })])));

    const evidence = $("evidence");
    clear(evidence);
    $("evidence-count").textContent = "(" + (v.evidence || []).length + ")";
    if (!(v.evidence || []).length) {
      evidence.appendChild(el("p", { class: "small", text: "No quote passed the verification guard. Nothing is claimed beyond the search outcome." }));
    }
    (v.evidence || []).forEach((ev) => {
      const item = el("div", { class: "evidence-item" });
      item.appendChild(el("div", null, [el("span", { class: "pill", text: ev.supports }), el("strong", { text: ev.title || "" })]));
      item.appendChild(el("div", { class: "quote", text: "“" + ev.quote + "”" }));
      const a = el("a", { href: ev.url, target: "_blank", rel: "noopener nofollow", text: ev.url });
      item.appendChild(el("div", { class: "src", text: "" })).appendChild(a);
      evidence.appendChild(item);
    });

    const guard = $("guard-box");
    clear(guard);
    const adj = v.adjustments || [];
    const dropped = v.dropped_evidence || [];
    if (adj.length || dropped.length) {
      guard.hidden = false;
      guard.appendChild(el("b", { text: "Deterministic guard actions" }));
      const ul = el("ul");
      adj.forEach((x) => ul.appendChild(el("li", { text: x })));
      dropped.forEach((x) => ul.appendChild(el("li", { text: "rejected quote (result #" + x.result_id + "): " + x.reason })));
      guard.appendChild(ul);
    } else { guard.hidden = true; }

    const t = record.telemetry || {};
    const cost = t.total_estimated_cost_usd != null ? "$" + Number(t.total_estimated_cost_usd).toFixed(6) : "—";
    $("telemetry-line").textContent =
      t.vision_model + " @ Nebius Token Factory · " + t.total_prompt_tokens + " in / " + t.total_completion_tokens + " out tokens · est. " + cost +
      " · " + t.tavily_searches + " search(es) · " + Math.round(t.total_latency_ms) + " ms";
    $("disclaimer").textContent = v.disclaimer || "";

    resultPanel.hidden = false;
    resultPanel.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function loadHistory() {
    const box = $("history");
    try {
      const resp = await fetch("/api/scans?limit=8");
      const data = await resp.json();
      const scans = data.scans || [];
      clear(box);
      if (!scans.length) {
        box.appendChild(el("span", { class: "small", text: "No scans yet." }));
        return;
      }
      scans.forEach((s) => {
        const meta = VERDICT_META[s.verdict] || VERDICT_META.NEEDS_MORE_INFO;
        const item = el("div", { class: "history-item", onclick: () => openScan(s.id) }, [
          el("span", { class: "badge " + meta.cls, text: meta.label }),
          el("span", { class: "t", text: s.title || s.id }),
          el("span", { class: "d", text: (s.created_at || "").replace("T", " ").slice(0, 16) + " UTC" }),
        ]);
        box.appendChild(item);
      });
    } catch (err) {
      clear(box);
      box.appendChild(el("span", { class: "small", text: "Could not load history." }));
    }
  }

  async function openScan(id) {
    try {
      const resp = await fetch("/api/scans/" + encodeURIComponent(id));
      if (!resp.ok) return;
      const record = await resp.json();
      record.report_url = "/scan/" + record.id;
      renderRecord(record);
    } catch (err) { /* ignore */ }
  }

  loadHistory();
})();

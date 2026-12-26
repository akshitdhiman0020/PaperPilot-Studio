/* Dashboard application controller for Intelligent PDF Creator */

(() => {
  const state = {
    currentView: "create",
    currentDoc: null,
    templates: [],
    deleteTargetId: null,
    isGenerating: false,
    stepTimer: null,
  };

  const VIEW_META = {
    create: {
      title: "PaperPilot Studio",
      subtitle: "Describe your topic and generate a professionally formatted PDF.",
    },
    overview: {
      title: "Workspace Overview",
      subtitle: "Live metrics, document breakdown, and recent activity.",
    },
    library: {
      title: "Document Library",
      subtitle: "Search, filter, preview, download, or manage your generated PDFs.",
    },
    templates: {
      title: "Quick Demo Templates",
      subtitle: "Pre-built English & Hindi prompts for instant generation.",
    },
  };

  const TOC_DEFAULT_TYPES = new Set(["Report", "Project Report", "Study Material"]);

  // Helpers
  const $ = (id) => document.getElementById(id);

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  function formatBytes(bytes) {
    const n = Number(bytes) || 0;
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    return `${(n / (1024 * 1024)).toFixed(2)} MB`;
  }

  function formatDate(isoStr) {
    if (!isoStr) return "—";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return isoStr;
    return d.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function showToast(message, type = "info", duration = 3800) {
    const container = $("toast-container");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateX(12px)";
      toast.style.transition = "opacity 0.2s ease, transform 0.2s ease";
      setTimeout(() => toast.remove(), 220);
    }, duration);
  }

  async function apiJson(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    let data = {};
    try {
      data = await res.json();
    } catch {
      data = {};
    }
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.status = res.status;
      err.fields = data.fields || {};
      throw err;
    }
    return data;
  }

  // Navigation & Views
  function switchView(viewName) {
    if (!VIEW_META[viewName]) viewName = "create";
    state.currentView = viewName;

    document.querySelectorAll(".view-section").forEach((sec) => {
      sec.classList.toggle("active", sec.id === `view-${viewName}`);
    });
    document.querySelectorAll(".sidebar-nav .nav-item[data-view]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });

    $("page-heading").textContent = VIEW_META[viewName].title;
    $("page-subheading").textContent = VIEW_META[viewName].subtitle;

    closeSidebar();

    if (viewName === "overview") {
      refreshStats();
      loadOverviewRecent();
    } else if (viewName === "library") {
      loadLibrary();
    }
  }

  function openSidebar() {
    $("sidebar").classList.add("open");
    $("sidebar-backdrop").classList.add("open");
  }
  function closeSidebar() {
    $("sidebar").classList.remove("open");
    $("sidebar-backdrop").classList.remove("open");
  }

  // Language Segmented Control
  function setLanguage(lang) {
    const target = lang === "Hindi" ? "Hindi" : "English";
    $("doc-language").value = target;
    document.querySelectorAll(".seg-btn").forEach((btn) => {
      const active = btn.dataset.lang === target;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-checked", active ? "true" : "false");
    });
  }

  // Form Population & Validation
  function fillFormFromTemplate(tpl) {
    if (!tpl) return;
    $("doc-title").value = tpl.title || "";
    $("doc-topic").value = tpl.topic || "";
    $("doc-description").value = tpl.description || "";
    $("doc-type").value = tpl.doc_type || "Report";
    $("doc-depth").value = tpl.depth || "Standard";
    $("doc-author").value = tpl.author || "";
    $("doc-institution").value = tpl.institution || "";
    $("doc-toc").checked = tpl.include_toc !== undefined ? Boolean(tpl.include_toc) : TOC_DEFAULT_TYPES.has(tpl.doc_type);
    setLanguage(tpl.language || "English");
    updateCharCounter();
    clearFieldErrors();
    switchView("create");
    showToast(`Loaded template: ${tpl.title}`, "info", 2800);
  }

  function updateCharCounter() {
    const len = ($("doc-description").value || "").length;
    $("desc-counter").textContent = `${len} / 2000`;
  }

  function clearFieldErrors() {
    ["title", "topic", "description", "doc_type"].forEach((key) => {
      const errEl = $(`err-${key}`);
      if (errEl) errEl.textContent = "";
      const inputEl = $(`doc-${key.replace("_", "-")}`);
      if (inputEl) inputEl.classList.remove("is-invalid");
    });
    const banner = $("form-error-banner");
    banner.textContent = "";
    banner.classList.add("hidden");
  }

  function showFieldErrors(fields, summaryMessage) {
    Object.entries(fields || {}).forEach(([key, msg]) => {
      const errEl = $(`err-${key}`);
      if (errEl) errEl.textContent = msg;
      const inputEl = $(`doc-${key.replace("_", "-")}`);
      if (inputEl) inputEl.classList.add("is-invalid");
    });
    if (summaryMessage) {
      const banner = $("form-error-banner");
      banner.textContent = summaryMessage;
      banner.classList.remove("hidden");
    }
  }

  function updateEstimate() {
    const depth = $("doc-depth").value;
    const density = $("doc-visual-density").value;
    const hasToc = $("doc-toc").checked;
    const hasImg = $("doc-images").checked;
    const hasDiag = $("doc-diagrams").checked;
    const hasChart = $("doc-charts").checked;

    const baseMap = { Concise: 3, Standard: 4, Comprehensive: 6 };
    const visBonus = density === "High" ? 3 : density === "Medium" ? 2 : 1;
    const enabledCount = (hasImg ? 1 : 0) + (hasDiag ? 1 : 0) + (hasChart ? 1 : 0);
    const estLow = baseMap[depth] + (hasToc ? 1 : 0) + (enabledCount > 0 ? Math.max(1, visBonus - 1) : 0);
    const estHigh = estLow + (enabledCount > 1 ? 2 : 1);

    $("est-pages").textContent = `${estLow}–${estHigh} pages`;
    const activeParts = [];
    if (hasImg) activeParts.push("Photos");
    if (hasDiag) activeParts.push("Diagrams");
    if (hasChart) activeParts.push("Charts");
    $("est-visuals").textContent = activeParts.length
      ? `${activeParts.join(", ")} (${density})`
      : "Text & tables only";
  }

  function validateForm() {
    clearFieldErrors();
    const payload = {
      title: $("doc-title").value.trim(),
      topic: $("doc-topic").value.trim(),
      description: $("doc-description").value.trim(),
      doc_type: $("doc-type").value,
      language: $("doc-language").value,
      author: $("doc-author").value.trim(),
      institution: $("doc-institution").value.trim(),
      depth: $("doc-depth").value,
      include_toc: $("doc-toc").checked,
      include_images: $("doc-images").checked,
      include_diagrams: $("doc-diagrams").checked,
      include_charts: $("doc-charts").checked,
      visual_density: $("doc-visual-density").value,
    };

    const errors = {};
    if (payload.title.length < 3) {
      errors.title = "Please enter a document title (at least 3 characters).";
    }
    if (payload.topic.length < 3) {
      errors.topic = "Please enter a clear topic (at least 3 characters).";
    }
    if (payload.description.length < 12) {
      errors.description = "Please add a short description (at least 12 characters).";
    }

    if (Object.keys(errors).length > 0) {
      showFieldErrors(errors, "Please complete all required fields before generating your PDF.");
      return null;
    }
    return payload;
  }

  // Loading Stepper
  function startLoading() {
    state.isGenerating = true;
    $("btn-generate").disabled = true;
    $("btn-regenerate").disabled = true;
    $("btn-generate").querySelector("span").textContent = "Generating...";
    $("preview-empty").classList.add("hidden");
    $("loading-overlay").classList.remove("hidden");

    const steps = Array.from(document.querySelectorAll("#progress-steps li"));
    steps.forEach((li, i) => {
      li.classList.remove("active", "done");
      if (i === 0) li.classList.add("active");
    });

    let current = 0;
    clearInterval(state.stepTimer);
    state.stepTimer = setInterval(() => {
      if (current < steps.length - 1) {
        steps[current].classList.remove("active");
        steps[current].classList.add("done");
        current += 1;
        steps[current].classList.add("active");
      }
    }, 1800);
  }

  function stopLoading(success = true) {
    clearInterval(state.stepTimer);
    state.isGenerating = false;
    $("btn-generate").disabled = false;
    $("btn-generate").querySelector("span").textContent = "Generate PDF";
    $("btn-regenerate").disabled = !state.currentDoc;

    if (success) {
      document.querySelectorAll("#progress-steps li").forEach((li) => {
        li.classList.remove("active");
        li.classList.add("done");
      });
    }
    setTimeout(() => {
      $("loading-overlay").classList.add("hidden");
    }, success ? 220 : 0);
  }

  // Preview Tabs & Rendering
  function switchPreviewTab(tab) {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      const isActive = btn.dataset.tab === tab;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-selected", isActive ? "true" : "false");
    });
    $("panel-pdf").classList.toggle("active", tab === "pdf");
    $("panel-visuals").classList.toggle("active", tab === "visuals");
    $("panel-outline").classList.toggle("active", tab === "outline");
  }

  function renderVisuals(doc) {
    const gallery = $("visuals-gallery");
    const countBadge = $("tab-visuals-count");
    const vs = doc.visual_summary || {};
    const items = Array.isArray(vs.items) ? vs.items : [];

    if (items.length > 0) {
      countBadge.textContent = items.length;
      countBadge.classList.remove("hidden");
    } else {
      countBadge.classList.add("hidden");
    }

    if (items.length === 0) {
      gallery.innerHTML = `
        <div class="visuals-empty">
          <h4>No Visual Assets Attached</h4>
          <p>Enable Photographs, Diagrams &amp; Flowcharts, or Charts &amp; Graphs and regenerate to embed visuals automatically.</p>
        </div>`;
      return;
    }

    const summaryBar = `
      <div class="visuals-summary-bar">
        <span class="vis-pill photo">${vs.photos_count || 0} Photos</span>
        <span class="vis-pill diagram">${vs.diagrams_count || 0} Diagrams</span>
        <span class="vis-pill chart">${vs.charts_count || 0} Charts</span>
        <span class="vis-pill table">${vs.tables_count || 0} Tables</span>
      </div>`;

    const cardsHtml = items
      .map((item) => {
        const badgeLabel = escapeHtml((item.subtype || item.kind || "visual").replace(/_/g, " "));
        const imgHtml = item.preview_url
          ? `<div class="vis-thumb-wrap"><img src="${item.preview_url}?t=${Date.now()}" alt="${escapeHtml(item.caption || item.title)}" loading="lazy" /></div>`
          : `<div class="vis-table-placeholder">Structured Comparison Table embedded directly in PDF</div>`;
        const creditHtml = item.credit
          ? `<div class="vis-credit">Source: ${item.source_url ? `<a href="${escapeHtml(item.source_url)}" target="_blank" rel="noopener">${escapeHtml(item.credit)}</a>` : escapeHtml(item.credit)}</div>`
          : item.is_illustrative
          ? `<div class="vis-credit">Illustrative educational estimate</div>`
          : "";
        return `
          <article class="vis-card">
            <div class="vis-card-head">
              <span class="vis-fig-label">${escapeHtml(item.figure_label || "Figure")}</span>
              <span class="vis-type-chip ${escapeHtml(item.kind || "diagram")}">${badgeLabel}</span>
            </div>
            ${imgHtml}
            <div class="vis-card-body">
              <h5>${escapeHtml(item.title || item.caption)}</h5>
              ${item.caption && item.caption !== item.title ? `<p class="vis-caption">${escapeHtml(item.caption)}</p>` : ""}
              ${item.explanation ? `<p class="vis-explain">${escapeHtml(item.explanation)}</p>` : ""}
              <div class="vis-meta-foot">
                <span>Chapter: ${escapeHtml(item.chapter || "—")}</span>
              </div>
              ${creditHtml}
            </div>
          </article>`;
      })
      .join("");

    gallery.innerHTML = `${summaryBar}<div class="vis-grid">${cardsHtml}</div>`;
  }

  function renderOutline(doc) {
    const container = $("outline-reader");
    const c = doc.content || {};
    const sections = Array.isArray(c.sections) ? c.sections : [];
    const intro = Array.isArray(c.introduction) ? c.introduction : [];
    const conclusion = Array.isArray(c.conclusion) ? c.conclusion : [];
    const takeaways = Array.isArray(c.key_takeaways) ? c.key_takeaways : [];
    const refs = Array.isArray(c.references) ? c.references : [];
    const isHindi = doc.language === "Hindi";

    let html = `
      <div class="outline-doc-header">
        <h3>${escapeHtml(doc.title)}</h3>
        <div class="outline-sub">${escapeHtml(c.subtitle || doc.topic)}</div>
        <div class="outline-exec">${escapeHtml(c.executive_summary || "")}</div>
      </div>
    `;

    let secNum = 1;
    html += `<div class="outline-section"><h4>${secNum}. ${isHindi ? "परिचय" : "Introduction"}</h4>`;
    intro.forEach((p) => {
      html += `<p>${escapeHtml(p)}</p>`;
    });
    html += `</div>`;

    sections.forEach((sec) => {
      secNum += 1;
      html += `<div class="outline-section"><h4>${secNum}. ${escapeHtml(sec.heading)}</h4>`;
      if (sec.overview) html += `<p>${escapeHtml(sec.overview)}</p>`;
      (sec.subsections || []).forEach((sub, idx) => {
        html += `<div class="outline-subsec"><h5>${secNum}.${idx + 1} ${escapeHtml(sub.subheading)}</h5>`;
        if (sub.explanation) html += `<p>${escapeHtml(sub.explanation)}</p>`;
        if (Array.isArray(sub.key_points) && sub.key_points.length) {
          html += `<ul class="outline-bullets">`;
          sub.key_points.forEach((kp) => {
            html += `<li>${escapeHtml(kp)}</li>`;
          });
          html += `</ul>`;
        }
        if (sub.example && sub.example.content) {
          html += `
            <div class="outline-example">
              <strong>${isHindi ? "उदाहरण" : "Example"}: ${escapeHtml(sub.example.title || "")}</strong>
              <p>${escapeHtml(sub.example.content)}</p>
            </div>
          `;
        }
        html += `</div>`;
      });
      html += `</div>`;
    });

    secNum += 1;
    html += `<div class="outline-section"><h4>${secNum}. ${isHindi ? "निष्कर्ष" : "Conclusion"}</h4>`;
    conclusion.forEach((p) => {
      html += `<p>${escapeHtml(p)}</p>`;
    });
    if (takeaways.length) {
      html += `<div class="outline-takeaways"><h5>${isHindi ? "मुख्य बिंदु" : "Key Takeaways"}</h5><ol>`;
      takeaways.forEach((tk) => {
        html += `<li>${escapeHtml(tk)}</li>`;
      });
      html += `</ol></div>`;
    }
    html += `</div>`;

    if (refs.length) {
      secNum += 1;
      html += `<div class="outline-section"><h4>${secNum}. ${isHindi ? "संदर्भ" : "References"}</h4><ul class="outline-bullets">`;
      refs.forEach((r) => {
        html += `<li>${escapeHtml(r)}</li>`;
      });
      html += `</ul></div>`;
    }

    container.innerHTML = html;
  }

  function displayDocument(doc) {
    state.currentDoc = doc;
    $("preview-empty").classList.add("hidden");
    $("panel-pdf").classList.remove("hidden");
    $("panel-visuals").classList.remove("hidden");
    $("panel-outline").classList.remove("hidden");
    $("doc-meta-strip").classList.remove("hidden");

    const openBtn = $("btn-open-pdf");
    const dlBtn = $("btn-download-pdf");
    openBtn.href = doc.preview_url;
    openBtn.classList.remove("disabled");
    openBtn.setAttribute("aria-disabled", "false");
    dlBtn.href = doc.download_url;
    dlBtn.classList.remove("disabled");
    dlBtn.setAttribute("aria-disabled", "false");
    $("btn-regenerate").disabled = false;

    $("meta-doc-type").textContent = doc.doc_type;
    $("meta-doc-lang").textContent = doc.language;
    const srcEl = $("meta-doc-source");
    srcEl.textContent = doc.source === "gemini" ? "Gemini Live AI" : "Smart Fallback";
    srcEl.className = `source-badge ${doc.source === "gemini" ? "gemini" : "fallback"}`;
    const totalVisuals = (doc.visual_summary && doc.visual_summary.total_visuals) || 0;
    $("meta-doc-visuals").textContent = `${totalVisuals} ${totalVisuals === 1 ? "visual" : "visuals"}`;
    $("meta-doc-pages").textContent = `${doc.page_count} ${doc.page_count === 1 ? "page" : "pages"}`;
    $("meta-doc-size").textContent = formatBytes(doc.file_size_bytes);

    const fbBanner = $("fallback-banner");
    if (doc.source === "fallback" && doc.fallback_reason) {
      $("fallback-banner-text").textContent = doc.fallback_reason;
      fbBanner.classList.remove("hidden");
    } else {
      fbBanner.classList.add("hidden");
    }

    // Cache-bust iframe preview URL so regeneration always refreshes cleanly
    $("pdf-iframe").src = `${doc.preview_url}?t=${Date.now()}`;
    renderVisuals(doc);
    renderOutline(doc);
    switchPreviewTab("pdf");
  }

  function resetWorkspace() {
    $("pdf-form").reset();
    $("doc-type").value = "Report";
    $("doc-depth").value = "Standard";
    $("doc-visual-density").value = "Medium";
    $("doc-toc").checked = true;
    $("doc-images").checked = true;
    $("doc-diagrams").checked = true;
    $("doc-charts").checked = true;
    setLanguage("English");
    updateCharCounter();
    updateEstimate();
    clearFieldErrors();

    state.currentDoc = null;
    $("pdf-iframe").src = "about:blank";
    $("visuals-gallery").innerHTML = "";
    $("tab-visuals-count").classList.add("hidden");
    $("outline-reader").innerHTML = "";
    $("panel-pdf").classList.add("hidden");
    $("panel-visuals").classList.add("hidden");
    $("panel-outline").classList.add("hidden");
    $("doc-meta-strip").classList.add("hidden");
    $("fallback-banner").classList.add("hidden");
    $("preview-empty").classList.remove("hidden");

    const openBtn = $("btn-open-pdf");
    const dlBtn = $("btn-download-pdf");
    openBtn.href = "#";
    openBtn.classList.add("disabled");
    openBtn.setAttribute("aria-disabled", "true");
    dlBtn.href = "#";
    dlBtn.classList.add("disabled");
    dlBtn.setAttribute("aria-disabled", "true");
    $("btn-regenerate").disabled = true;

    showToast("Workspace reset. Ready for a new document.", "info", 2200);
  }

  // Generate Flow
  async function handleGenerate() {
    if (state.isGenerating) return;
    const payload = validateForm();
    if (!payload) return;

    startLoading();
    try {
      const data = await apiJson("/api/documents/generate", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const doc = data.document;
      stopLoading(true);
      displayDocument(doc);
      refreshStats();

      if (doc.source === "gemini") {
        showToast(`PDF generated with Gemini AI (${doc.page_count} pages)!`, "success");
      } else {
        showToast(`PDF created with Smart Fallback (${doc.page_count} pages).`, "warning", 4600);
      }
    } catch (err) {
      stopLoading(false);
      if (state.currentDoc) {
        $("panel-pdf").classList.remove("hidden");
        $("panel-visuals").classList.remove("hidden");
        $("panel-outline").classList.remove("hidden");
      } else {
        $("preview-empty").classList.remove("hidden");
      }
      showFieldErrors(err.fields, err.message);
      showToast(err.message || "Could not generate PDF.", "error", 5000);
    }
  }

  // Load Document Into Studio
  async function openDocumentInStudio(docId) {
    try {
      const data = await apiJson(`/api/documents/${docId}`);
      const doc = data.document;
      $("doc-title").value = doc.title;
      $("doc-topic").value = doc.topic;
      $("doc-description").value = doc.description;
      $("doc-type").value = doc.doc_type;
      $("doc-depth").value = doc.depth || "Standard";
      $("doc-author").value = doc.author || "";
      $("doc-institution").value = doc.institution || "";
      $("doc-toc").checked = Boolean(doc.include_toc);
      if (typeof doc.include_images === "boolean") $("doc-images").checked = doc.include_images;
      if (typeof doc.include_diagrams === "boolean") $("doc-diagrams").checked = doc.include_diagrams;
      if (typeof doc.include_charts === "boolean") $("doc-charts").checked = doc.include_charts;
      if (doc.visual_density) $("doc-visual-density").value = doc.visual_density;
      setLanguage(doc.language);
      updateCharCounter();
      updateEstimate();
      clearFieldErrors();

      displayDocument(doc);
      switchView("create");
    } catch (err) {
      showToast(err.message || "Failed to load document.", "error");
    }
  }

  // Stats & Overview
  async function refreshStats() {
    try {
      const s = await apiJson("/api/stats");
      $("sidebar-doc-count").textContent = s.total_documents;
      $("kpi-total-docs").textContent = s.total_documents;
      $("kpi-total-pages").textContent = s.total_pages;
      $("kpi-ai-docs").textContent = s.ai_generated;
      $("kpi-lang-split").textContent = `${s.english_count} / ${s.hindi_count}`;

      $("ov-total-docs").textContent = s.total_documents;
      $("ov-total-pages").textContent = s.total_pages;
      $("ov-total-size").textContent = formatBytes(s.total_bytes);
      $("ov-lang-split").textContent = `${s.english_count} EN · ${s.hindi_count} HI`;

      const chartEl = $("overview-type-chart");
      if (!s.by_type || s.by_type.length === 0) {
        chartEl.innerHTML = `<p style="color:#64748b;font-size:0.88rem;">Generate your first PDF to see type distribution.</p>`;
      } else {
        const maxCount = Math.max(...s.by_type.map((t) => t.count), 1);
        chartEl.innerHTML = s.by_type
          .map(
            (t) => `
          <div class="type-bar-row">
            <div class="type-bar-head"><span>${escapeHtml(t.doc_type)}</span><span>${t.count}</span></div>
            <div class="type-bar-track"><div class="type-bar-fill" style="width:${Math.round((t.count / maxCount) * 100)}%"></div></div>
          </div>`
          )
          .join("");
      }
    } catch {
      // Quietly ignore transient stats failures
    }
  }

  async function loadOverviewRecent() {
    try {
      const data = await apiJson("/api/documents");
      const listEl = $("overview-recent-list");
      const recent = (data.documents || []).slice(0, 5);
      if (recent.length === 0) {
        listEl.innerHTML = `
          <div class="library-empty" style="padding:2rem 1rem;">
            <p>No PDFs generated yet.</p>
            <button type="button" class="btn btn-primary btn-sm" id="ov-create-btn">Create First PDF</button>
          </div>`;
        const btn = $("ov-create-btn");
        if (btn) btn.addEventListener("click", () => switchView("create"));
        return;
      }

      listEl.innerHTML = recent
        .map(
          (doc) => `
        <div class="recent-item">
          <div class="recent-item-info">
            <strong>${escapeHtml(doc.title)}</strong>
            <div class="recent-item-meta">
              <span class="doc-badge">${escapeHtml(doc.doc_type)}</span>
              <span class="lang-tag">${escapeHtml(doc.language)}</span>
              <span>${doc.page_count} pp</span>
              <span>•</span>
              <span>${formatDate(doc.created_at)}</span>
            </div>
          </div>
          <div class="recent-item-actions">
            <button type="button" class="btn btn-secondary btn-sm" data-open-id="${doc.id}">Preview</button>
            <a class="btn btn-primary btn-sm" href="${doc.download_url}">PDF</a>
          </div>
        </div>`
        )
        .join("");

      listEl.querySelectorAll("[data-open-id]").forEach((btn) => {
        btn.addEventListener("click", () => openDocumentInStudio(btn.dataset.openId));
      });
    } catch {
      // ignore
    }
  }

  // Library CRUD
  async function loadLibrary() {
    const search = $("library-search").value.trim();
    const docType = $("filter-type").value;
    const language = $("filter-lang").value;
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (docType && docType !== "all") params.set("doc_type", docType);
    if (language && language !== "all") params.set("language", language);

    try {
      const data = await apiJson(`/api/documents?${params.toString()}`);
      const docs = data.documents || [];
      const tbody = $("library-tbody");
      const empty = $("library-empty");

      if (docs.length === 0) {
        tbody.innerHTML = "";
        empty.classList.remove("hidden");
        return;
      }
      empty.classList.add("hidden");

      tbody.innerHTML = docs
        .map(
          (doc) => `
        <tr>
          <td class="table-title-cell">
            <strong>${escapeHtml(doc.title)}</strong>
            <span>${escapeHtml(doc.topic)}</span>
          </td>
          <td><span class="doc-badge">${escapeHtml(doc.doc_type)}</span></td>
          <td><span class="lang-tag">${escapeHtml(doc.language)}</span></td>
          <td><span class="source-badge ${doc.source === "gemini" ? "gemini" : "fallback"}">${doc.source === "gemini" ? "Gemini AI" : "Fallback"}</span></td>
          <td>${doc.page_count} pp · ${formatBytes(doc.file_size_bytes)}</td>
          <td style="color:#64748b;font-size:0.81rem;">${formatDate(doc.created_at)}</td>
          <td style="text-align:right;">
            <div class="row-actions">
              <button type="button" class="icon-btn" title="Preview in Studio" data-preview-id="${doc.id}">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
              </button>
              <a class="icon-btn" title="Download PDF" href="${doc.download_url}">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
              </a>
              <button type="button" class="icon-btn danger" title="Delete PDF" data-delete-id="${doc.id}" data-delete-title="${escapeHtml(doc.title)}">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>
              </button>
            </div>
          </td>
        </tr>`
        )
        .join("");

      tbody.querySelectorAll("[data-preview-id]").forEach((btn) => {
        btn.addEventListener("click", () => openDocumentInStudio(btn.dataset.previewId));
      });
      tbody.querySelectorAll("[data-delete-id]").forEach((btn) => {
        btn.addEventListener("click", () => openDeleteModal(btn.dataset.deleteId, btn.dataset.deleteTitle));
      });
    } catch (err) {
      showToast(err.message || "Failed to load document library.", "error");
    }
  }

  // Delete Modal
  function openDeleteModal(id, title) {
    state.deleteTargetId = id;
    $("delete-modal-desc").textContent = `Permanently delete "${title}" and remove its PDF file from disk?`;
    $("delete-modal").classList.remove("hidden");
  }
  function closeDeleteModal() {
    state.deleteTargetId = null;
    $("delete-modal").classList.add("hidden");
  }
  async function confirmDelete() {
    if (!state.deleteTargetId) return;
    const id = state.deleteTargetId;
    try {
      await apiJson(`/api/documents/${id}`, { method: "DELETE" });
      closeDeleteModal();
      showToast("Document deleted.", "info");
      if (state.currentDoc && String(state.currentDoc.id) === String(id)) {
        resetWorkspace();
      }
      refreshStats();
      loadLibrary();
    } catch (err) {
      showToast(err.message || "Failed to delete document.", "error");
    }
  }

  // Initialize
  function init() {
    try {
      state.templates = JSON.parse($("templates-data").textContent || "[]");
    } catch {
      state.templates = [];
    }

    // Sidebar view switches
    document.querySelectorAll(".sidebar-nav .nav-item[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });
    document.querySelectorAll("[data-goto-view]").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.gotoView));
    });

    $("sidebar-open").addEventListener("click", openSidebar);
    $("sidebar-close").addEventListener("click", closeSidebar);
    $("sidebar-backdrop").addEventListener("click", closeSidebar);

    // Language toggle
    document.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => setLanguage(btn.dataset.lang));
    });

    // Auto-update TOC default & estimate
    $("doc-type").addEventListener("change", (e) => {
      $("doc-toc").checked = TOC_DEFAULT_TYPES.has(e.target.value);
      updateEstimate();
    });
    ["doc-depth", "doc-visual-density", "doc-toc", "doc-images", "doc-diagrams", "doc-charts"].forEach((id) => {
      const el = $(id);
      if (el) el.addEventListener("change", updateEstimate);
    });
    updateEstimate();

    $("doc-description").addEventListener("input", updateCharCounter);
    updateCharCounter();

    // Form submit & action buttons
    $("pdf-form").addEventListener("submit", (e) => {
      e.preventDefault();
      handleGenerate();
    });
    $("btn-regenerate").addEventListener("click", handleGenerate);
    $("btn-reset").addEventListener("click", resetWorkspace);

    $("btn-quick-fill").addEventListener("click", () => {
      const lang = $("doc-language").value;
      const match = state.templates.find((t) => t.language === lang) || state.templates[0];
      fillFormFromTemplate(match);
    });
    $("btn-jump-templates").addEventListener("click", () => switchView("templates"));

    // Preview tabs
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchPreviewTab(btn.dataset.tab));
    });

    // Library filters with debounce
    let searchTimer = null;
    $("library-search").addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(loadLibrary, 220);
    });
    $("filter-type").addEventListener("change", loadLibrary);
    $("filter-lang").addEventListener("change", loadLibrary);

    // Template cards
    document.querySelectorAll(".use-tpl-btn").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const tpl = state.templates.find((t) => t.id === btn.dataset.templateId);
        fillFormFromTemplate(tpl);
      });
    });
    document.querySelectorAll(".interactive-tpl").forEach((card) => {
      card.addEventListener("click", () => {
        const tpl = state.templates.find((t) => t.id === card.dataset.templateId);
        fillFormFromTemplate(tpl);
      });
    });

    // Delete modal controls
    $("delete-cancel").addEventListener("click", closeDeleteModal);
    $("delete-confirm").addEventListener("click", confirmDelete);
    $("delete-modal").addEventListener("click", (e) => {
      if (e.target === $("delete-modal")) closeDeleteModal();
    });

    // Pre-fill from landing page ?template=<id> query param
    const urlParams = new URLSearchParams(window.location.search);
    const tplId = urlParams.get("template");
    if (tplId) {
      const match = state.templates.find((t) => t.id === tplId);
      if (match) fillFormFromTemplate(match);
    }

    refreshStats();
  }

  document.addEventListener("DOMContentLoaded", init);
})();

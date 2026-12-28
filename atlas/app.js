/* Animal Disease Atlas — Static Client Explorer (Zero External JS Dependencies) */
(() => {
  const EXOTIC_AQUATIC_SET = new Set([
    "Lagomorph", "Rodent", "Ferret", "Avian", "Fish", "Bee", "Camelid",
    "Reptile", "Amphibian", "Hedgehog", "SugarGlider", "Invertebrate", "Wildlife", "Marine",
  ]);

  const STATE = {
    view: "outlook",
    speciesScope: "ALL",
    data: {
      summary: null,
      species: null,
      diseases: null,
      therapeutics: null,
      regulatory: null,
      essential: null,
      taxonomy: null,
    },
    diseases: { q: "", organ: "ALL", cat: "ALL", gap: "ALL", review: "ALL", flag: "ALL", page: 1, selectedId: null },
    therapeutics: { q: "", jur: "ALL", mod: "ALL", flag: "ALL", page: 1, selectedId: null },
    regulatory: { q: "", jur: "ALL", cat: "ALL", status: "ALL", mod: "ALL", page: 1, selectedId: null },
    essential: { q: "", tier: "ALL", cat: "ALL", jur: "ALL" },
  };

  const PAGE_SIZE = 40;
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmt(n) {
    return Number(n || 0).toLocaleString("en-US");
  }

  function matchesSpeciesScope(spList) {
    if (STATE.speciesScope === "ALL") return true;
    const list = spList || [];
    if (STATE.speciesScope === "EXOTIC_AQUATIC") {
      return list.some((s) => EXOTIC_AQUATIC_SET.has(s));
    }
    return list.includes(STATE.speciesScope);
  }

  async function loadJSON(name, file) {
    if (STATE.data[name]) return STATE.data[name];
    const resp = await fetch(`data/${file}`);
    if (!resp.ok) throw new Error(`Failed to load data/${file} (${resp.status})`);
    const parsed = await resp.json();
    STATE.data[name] = parsed;
    return parsed;
  }

  async function ensureCoreData() {
    await Promise.all([
      loadJSON("summary", "summary.json"),
      loadJSON("species", "species.json"),
      loadJSON("diseases", "diseases.json"),
      loadJSON("therapeutics", "therapeutics.json"),
      loadJSON("essential", "essential_medicines.json"),
      loadJSON("taxonomy", "taxonomy_map.json"),
    ]);
  }

  function updateKPIs() {
    const summary = STATE.data.summary;
    const diseases = STATE.data.diseases.diseases;
    const therapeutics = STATE.data.therapeutics.therapeutics;
    const speciesList = STATE.data.species.species;

    if (STATE.speciesScope === "ALL") {
      const k = summary.kpis;
      const g = summary.treatment_gaps;
      $("#kpi-diseases").textContent = fmt(k.disease_concepts);
      $("#kpi-species").textContent = fmt(k.species_covered);
      $("#kpi-therapeutics").textContent = fmt(k.therapeutic_entities);
      $("#kpi-links").textContent = fmt(k.drug_condition_species_links);
      $("#kpi-regulatory").textContent = fmt(k.regulatory_records);
      $("#kpi-reports").textContent = fmt(k.source_reports);

      $("#gap-approved").textContent = fmt(g.approval_linked);
      $("#gap-mums").textContent = fmt(g.mums_or_conditional_only);
      $("#gap-missing").textContent = fmt(g.no_approval_link);
      $("#gap-reviewed").textContent = fmt(g.guideline_or_essential_reviewed);
      $("#gap-unassessed").textContent = fmt(g.not_assessed);
    } else {
      const scopedDis = diseases.filter((d) => matchesSpeciesScope(d.species));
      const scopedTh = therapeutics.filter((t) => matchesSpeciesScope(t.species));
      const scopedSp = speciesList.filter((s) => matchesSpeciesScope([s.id]));
      const regCount = scopedSp.reduce((acc, s) => acc + s.regulatory_records, 0);
      const aeCount = scopedSp.reduce((acc, s) => acc + s.openfda_ae_reports, 0);
      const linkCount = scopedDis.reduce((acc, d) => acc + d.therapeutic_count, 0);

      $("#kpi-diseases").textContent = fmt(scopedDis.length);
      $("#kpi-species").textContent = fmt(scopedSp.length);
      $("#kpi-therapeutics").textContent = fmt(scopedTh.length);
      $("#kpi-links").textContent = fmt(linkCount);
      $("#kpi-regulatory").textContent = fmt(regCount);
      $("#kpi-reports").textContent = fmt(regCount + aeCount);

      $("#gap-approved").textContent = fmt(scopedDis.filter((d) => d.approval_status === "approval_linked").length);
      $("#gap-mums").textContent = fmt(scopedDis.filter((d) => d.approval_status === "mums_or_conditional").length);
      $("#gap-missing").textContent = fmt(scopedDis.filter((d) => d.approval_status === "no_approval_link").length);
      $("#gap-reviewed").textContent = fmt(scopedDis.filter((d) => d.clinical_review_status === "reviewed").length);
      $("#gap-unassessed").textContent = fmt(scopedDis.filter((d) => d.clinical_review_status !== "reviewed").length);
    }

    const built = (summary.built_at || "").slice(0, 10);
    $("#footer-meta").textContent = `Animal Meridian by OpenVet · Build ${built} · MIT Code / Public Reference Data`;
  }

  function tierBadge(tier) {
    if (tier === "1_approved" || tier === "approval_linked") return `<span class="badge sage">Approval linked</span>`;
    if (tier === "2_mums_conditional" || tier === "mums_or_conditional") return `<span class="badge honey">MUMS / Conditional</span>`;
    if (tier === "3_guideline_extralabel" || tier === "reviewed") return `<span class="badge mineral">Guideline / Extralabel</span>`;
    return `<span class="badge rose">No approval link</span>`;
  }

  function setView(viewName, hashSync = true) {
    STATE.view = viewName;
    $$(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === viewName));
    if (hashSync && location.hash !== `#${viewName}`) {
      history.replaceState(null, "", `#${viewName}`);
    }
    renderView();
  }

  async function renderView() {
    const root = $("#view-root");
    try {
      if (STATE.view === "outlook") renderOutlook(root);
      else if (STATE.view === "species") renderSpecies(root);
      else if (STATE.view === "diseases") renderDiseases(root);
      else if (STATE.view === "therapeutics") renderTherapeutics(root);
      else if (STATE.view === "regulatory") {
        if (!STATE.data.regulatory) {
          root.innerHTML = `<div class="loading-box">Loading US, EU, and UK regulatory catalog…</div>`;
          await loadJSON("regulatory", "regulatory.json");
        }
        renderRegulatory(root);
      } else if (STATE.view === "essential") renderEssential(root);
      else if (STATE.view === "world") renderWorld(root);
      else if (STATE.view === "comparative") renderComparative(root);
      else if (STATE.view === "taxonomy") renderTaxonomy(root);
    } catch (err) {
      root.innerHTML = `<div class="loading-box">Error loading view: ${esc(err.message)}</div>`;
    }
  }

  /* -----------------------------------------------------------------------
   * VIEW 1: OUTLOOK
   * ----------------------------------------------------------------------- */
  function renderOutlook(root) {
    const summary = STATE.data.summary;
    const diseases = STATE.data.diseases.diseases.filter((d) => matchesSpeciesScope(d.species));
    const speciesList = STATE.data.species.species.filter((s) => matchesSpeciesScope([s.id]));

    // Regulatory catalogs flattened
    const catalogRows = [];
    for (const jur of ["US", "EU", "UK"]) {
      const cats = summary.jurisdictions[jur]?.catalogs || {};
      for (const [name, cnt] of Object.entries(cats)) {
        catalogRows.push({ jur, name, count: cnt });
      }
    }
    catalogRows.sort((a, b) => b.count - a.count);
    const maxCat = Math.max(1, ...catalogRows.map((c) => c.count));

    // Organ systems scoped
    const organMap = new Map();
    for (const d of diseases) organMap.set(d.organ_system, (organMap.get(d.organ_system) || 0) + 1);
    const organs = Array.from(organMap.entries()).sort((a, b) => b[1] - a[1]);
    const maxOrgan = Math.max(1, ...organs.map((o) => o[1]));

    // Disease groups scoped
    const groupMap = new Map();
    for (const d of diseases) {
      if (!groupMap.has(d.category)) {
        groupMap.set(d.category, { name: d.category, total: 0, approved: 0, mums: 0, guideline: 0, gap: 0 });
      }
      const g = groupMap.get(d.category);
      g.total += 1;
      if (d.approval_status === "approval_linked") g.approved += 1;
      else if (d.approval_status === "mums_or_conditional") g.mums += 1;
      else if (d.clinical_review_status === "reviewed") g.guideline += 1;
      else g.gap += 1;
    }
    const groups = Array.from(groupMap.values()).sort((a, b) => b.total - a.total);

    const asymmetries = summary.us_eu_uk_asymmetries || [];
    const topAE = [...speciesList].filter((s) => s.openfda_ae_reports > 0).sort((a, b) => b.openfda_ae_reports - a.openfda_ae_reports).slice(0, 10);
    const maxAE = Math.max(1, ...topAE.map((s) => s.openfda_ae_reports));

    root.innerHTML = `
      <div class="section-head">
        <div class="section-kicker">Animal Disease Atlas / Outlook</div>
        <h2>The veterinary treatment landscape</h2>
        <p>Regulatory coverage across US, EU, and UK authorities alongside MONDO disease classification and evidence gaps.</p>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="section-kicker">01 / Regulatory &amp; Biologics</div>
          <div class="card-title">US, EU, and UK regulatory registries</div>
          <div class="card-sub">${fmt(summary.kpis.regulatory_records)} total product &amp; biologic records indexed across authorities.</div>
          <div class="bar-list">
            ${catalogRows.map((c) => `
              <div class="bar-row clickable" data-jump-reg-cat="${esc(c.name)}">
                <div class="bar-label"><span class="badge mineral">${esc(c.jur)}</span> ${esc(c.name)}</div>
                <div class="bar-track"><div class="bar-fill" style="width:${Math.max(2, (c.count / maxCat) * 100)}%"></div></div>
                <div class="bar-val">${fmt(c.count)}</div>
              </div>
            `).join("")}
          </div>
        </div>

        <div class="card">
          <div class="section-kicker">02 / Transatlantic Asymmetry</div>
          <div class="card-title">EU / UK approved companion drugs lacking US label link</div>
          <div class="card-sub">Molecules active for dogs/cats in EMA or UK VMD without an active US animal prescription SPL match in this snapshot.</div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Therapeutic</th><th>Species</th><th>Approved in</th><th>Human FDA/EMA</th><th class="num">EU/UK records</th></tr></thead>
              <tbody>
                ${asymmetries.slice(0, 10).map((a) => `
                  <tr class="clickable" data-jump-thera="${esc(a.id)}">
                    <td><strong>${esc(a.name)}</strong> ${a.wsava_tier ? `<span class="badge mineral">WSAVA ${esc(a.wsava_tier)}</span>` : ""}</td>
                    <td>${a.species.map((s) => `<span class="badge">${esc(s)}</span>`).join(" ")}</td>
                    <td>${a.approved_in.map((j) => `<span class="badge sage">${esc(j)}</span>`).join(" ")}</td>
                    <td>${a.human_approved ? `<span class="badge honey">Yes (ELDU candidate)</span>` : "No"}</td>
                    <td class="num">${fmt(a.active_record_count)}</td>
                  </tr>
                `).join("") || `<tr><td colspan="5">No asymmetries detected for this filter.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="section-kicker">03 / Classification</div>
          <div class="card-title">Disease concepts by primary organ system</div>
          <div class="card-sub">${fmt(diseases.length)} disease concepts in current species scope. Click any bar to explore.</div>
          <div class="bar-list">
            ${organs.map(([name, cnt]) => `
              <div class="bar-row clickable" data-jump-organ="${esc(name)}">
                <div class="bar-label">${esc(name)}</div>
                <div class="bar-track"><div class="bar-fill" style="width:${Math.max(2, (cnt / maxOrgan) * 100)}%"></div></div>
                <div class="bar-val">${fmt(cnt)}</div>
              </div>
            `).join("")}
          </div>
        </div>

        <div class="card">
          <div class="section-kicker">04 / Coverage</div>
          <div class="card-title">Evidence coverage by disease group</div>
          <div class="card-sub">Share of diseases with linked approval, MUMS/conditional, guideline review, or unlinked treatment gap.</div>
          <div class="legend">
            <span><i class="legend-dot" style="background:#3D7358"></i>Approval linked</span>
            <span><i class="legend-dot" style="background:#B88B38"></i>MUMS / Conditional</span>
            <span><i class="legend-dot" style="background:#4F7180"></i>Guideline only</span>
            <span><i class="legend-dot" style="background:#C2584A"></i>No approval link</span>
          </div>
          <div class="bar-list">
            ${groups.map((g) => {
              const pApp = (g.approved / g.total) * 100;
              const pMums = (g.mums / g.total) * 100;
              const pGl = (g.guideline / g.total) * 100;
              const pGap = (g.gap / g.total) * 100;
              return `
                <div class="bar-row clickable" data-jump-cat="${esc(g.name)}">
                  <div class="bar-label">${esc(g.name)}</div>
                  <div class="bar-track" title="Approved: ${g.approved} | MUMS: ${g.mums} | Guideline: ${g.guideline} | Gap: ${g.gap}">
                    <div class="bar-fill sage" style="width:${pApp}%"></div>
                    <div class="bar-fill honey" style="width:${pMums}%"></div>
                    <div class="bar-fill review" style="width:${pGl}%"></div>
                    <div class="bar-fill rose" style="width:${pGap}%"></div>
                  </div>
                  <div class="bar-val">${fmt(g.total)}</div>
                </div>
              `;
            }).join("")}
          </div>
        </div>
      </div>

      <div class="card">
        <div class="section-kicker">05 / Pharmacovigilance Context (openFDA Animal &amp; Veterinary)</div>
        <div class="card-title">Aggregate adverse event reporting volume by species (${fmt(summary.kpis.openfda_ae_reports)} reports)</div>
        <div class="card-sub">Unadjusted reporting counts from openFDA CVM. Higher reporting volume reflects product usage and reporting behavior, not comparative drug risk.</div>
        <div class="bar-list">
          ${topAE.map((s) => `
            <div class="bar-row clickable" data-set-species="${esc(s.id)}">
              <div class="bar-label">${esc(s.label)} (${esc(s.common_name)})</div>
              <div class="bar-track"><div class="bar-fill" style="width:${Math.max(1.5, (s.openfda_ae_reports / maxAE) * 100)}%"></div></div>
              <div class="bar-val">${fmt(s.openfda_ae_reports)}</div>
            </div>
          `).join("")}
        </div>
      </div>
    `;

    root.querySelectorAll("[data-jump-organ]").forEach((el) => {
      el.addEventListener("click", () => {
        STATE.diseases.organ = el.dataset.jumpOrgan;
        STATE.diseases.page = 1;
        setView("diseases");
      });
    });
    root.querySelectorAll("[data-jump-cat]").forEach((el) => {
      el.addEventListener("click", () => {
        STATE.diseases.cat = el.dataset.jumpCat;
        STATE.diseases.page = 1;
        setView("diseases");
      });
    });
    root.querySelectorAll("[data-jump-reg-cat]").forEach((el) => {
      el.addEventListener("click", () => {
        STATE.regulatory.cat = el.dataset.jumpRegCat;
        STATE.regulatory.page = 1;
        setView("regulatory");
      });
    });
    root.querySelectorAll("[data-jump-thera]").forEach((el) => {
      el.addEventListener("click", () => {
        STATE.therapeutics.selectedId = el.dataset.jumpThera;
        setView("therapeutics");
      });
    });
    root.querySelectorAll("[data-set-species]").forEach((el) => {
      el.addEventListener("click", () => setGlobalSpecies(el.dataset.setSpecies));
    });
  }

  /* -----------------------------------------------------------------------
   * VIEW 2: SPECIES (ALL 23 CANONICAL SPECIES)
   * ----------------------------------------------------------------------- */
  function renderSpecies(root) {
    const list = STATE.data.species.species;
    root.innerHTML = `
      <div class="section-head">
        <div class="section-kicker">Cross-Species Matrix · OpenVet Species Ontology &amp; NCBITaxon</div>
        <h2>All 23 species — Companion, Equine, Livestock, Exotics, Aquatic &amp; Wildlife</h2>
        <p>Click any species row to filter the entire Atlas to that species. Minor-species status follows FDA MUMS statutory definitions.</p>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Species</th>
                <th>NCBITaxon</th>
                <th>Contexts</th>
                <th>Food / MUMS</th>
                <th class="num">Diseases</th>
                <th class="num">Approval linked</th>
                <th class="num">Unlinked gaps</th>
                <th class="num">Approved molecules</th>
                <th class="num">Regulatory records</th>
                <th class="num">Biologics</th>
                <th class="num">MUMS</th>
                <th class="num">Zoonoses</th>
              </tr>
            </thead>
            <tbody>
              ${list.map((s) => `
                <tr class="clickable" data-set-species="${esc(s.id)}">
                  <td><strong>${esc(s.label)}</strong><div style="font-size:11px;color:var(--ink-muted)">${esc(s.common_name)} · <em>${esc(s.scientific_name)}</em></div></td>
                  <td class="mono">${esc(s.ncbi_taxon)}</td>
                  <td>${s.contexts.map((c) => `<span class="badge">${esc(c)}</span>`).join(" ")}</td>
                  <td>
                    ${s.food_producing ? `<span class="badge honey">Food animal</span>` : `<span class="badge">Non-food</span>`}
                    ${s.us_minor_species ? `<span class="badge mineral">US MUMS</span>` : ""}
                  </td>
                  <td class="num">${fmt(s.disease_count)}</td>
                  <td class="num" style="color:var(--sage-ink);font-weight:600">${fmt(s.approval_linked_diseases)}</td>
                  <td class="num" style="color:var(--rose-ink)">${fmt(s.unlinked_gap_diseases)}</td>
                  <td class="num">${fmt(s.approved_therapeutics)}</td>
                  <td class="num">${fmt(s.regulatory_records)}</td>
                  <td class="num">${fmt(s.biologic_records)}</td>
                  <td class="num">${fmt(s.mums_records)}</td>
                  <td class="num">${fmt(s.zoonotic_diseases)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
    root.querySelectorAll("[data-set-species]").forEach((el) => {
      el.addEventListener("click", () => {
        setGlobalSpecies(el.dataset.setSpecies);
        setView("diseases");
      });
    });
  }

  /* -----------------------------------------------------------------------
   * VIEW 3: DISEASES (3-COLUMN EXPLORER)
   * ----------------------------------------------------------------------- */
  function renderDiseases(root) {
    const all = STATE.data.diseases.diseases;
    const f = STATE.diseases;
    const q = f.q.trim().toLowerCase();

    const organs = [...new Set(all.map((d) => d.organ_system))].sort();
    const cats = [...new Set(all.map((d) => d.category))].sort();

    const filtered = all.filter((d) => {
      if (!matchesSpeciesScope(d.species)) return false;
      if (f.organ !== "ALL" && d.organ_system !== f.organ) return false;
      if (f.cat !== "ALL" && d.category !== f.cat) return false;
      if (f.gap !== "ALL" && d.approval_status !== f.gap) return false;
      if (f.review !== "ALL" && d.clinical_review_status !== f.review) return false;
      if (f.flag === "omia" && !d.omia_ids.length) return false;
      if (f.flag === "zoonotic" && !d.is_zoonotic) return false;
      if (f.flag === "woah" && !d.woah_listed) return false;
      if (f.flag === "human" && !d.human_analogue) return false;
      if (q) {
        const hay = `${d.name} ${d.id} ${(d.synonyms || []).join(" ")} ${(d.omia_ids || []).join(" ")} ${d.definition}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    if (f.page > totalPages) f.page = totalPages;
    const slice = filtered.slice((f.page - 1) * PAGE_SIZE, f.page * PAGE_SIZE);
    const selected = filtered.find((d) => d.id === f.selectedId) || slice[0] || null;
    if (selected) f.selectedId = selected.id;

    root.innerHTML = `
      <div class="search-bar">
        <input class="search-input" id="dis-q" type="search" value="${esc(f.q)}" placeholder="Search disease, synonym, MONDO ID, or OMIA ID (e.g., osteoarthritis, parvovirus, OMIA:000)…" />
      </div>
      <div class="chip-bar">
        <button class="chip ${f.gap === "approval_linked" ? "active" : ""}" data-dis-chip="gap:approval_linked">Approval linked</button>
        <button class="chip ${f.gap === "mums_or_conditional" ? "active" : ""}" data-dis-chip="gap:mums_or_conditional">MUMS / Conditional</button>
        <button class="chip ${f.gap === "no_approval_link" ? "active" : ""}" data-dis-chip="gap:no_approval_link">No approval link</button>
        <button class="chip ${f.review === "reviewed" ? "active" : ""}" data-dis-chip="review:reviewed">Guideline reviewed</button>
        <button class="chip ${f.flag === "omia" ? "active" : ""}" data-dis-chip="flag:omia">OMIA genetic</button>
        <button class="chip ${f.flag === "zoonotic" ? "active" : ""}" data-dis-chip="flag:zoonotic">Zoonotic</button>
        <button class="chip ${f.flag === "woah" ? "active" : ""}" data-dis-chip="flag:woah">WOAH listed</button>
        <button class="chip ${f.flag === "human" ? "active" : ""}" data-dis-chip="flag:human">Has human analogue</button>
      </div>

      <div class="explorer">
        <aside class="refine-panel">
          <div class="refine-head"><h3>Refine</h3><button class="btn-reset" id="dis-reset">Reset</button></div>
          <div class="facet">
            <label for="dis-organ">Organ system</label>
            <select id="dis-organ"><option value="ALL">All organ systems</option>${organs.map((o) => `<option value="${esc(o)}" ${f.organ === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>
          </div>
          <div class="facet">
            <label for="dis-cat">Disease category</label>
            <select id="dis-cat"><option value="ALL">All categories</option>${cats.map((c) => `<option value="${esc(c)}" ${f.cat === c ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>
          </div>
          <div class="facet">
            <label for="dis-gap">Approval evidence</label>
            <select id="dis-gap">
              <option value="ALL">Any status</option>
              <option value="approval_linked" ${f.gap === "approval_linked" ? "selected" : ""}>Approval linked</option>
              <option value="mums_or_conditional" ${f.gap === "mums_or_conditional" ? "selected" : ""}>MUMS / Conditional</option>
              <option value="no_approval_link" ${f.gap === "no_approval_link" ? "selected" : ""}>No approval link</option>
            </select>
          </div>
          <div class="facet">
            <label for="dis-flag">Crosswalk &amp; One Health</label>
            <select id="dis-flag">
              <option value="ALL">Any</option>
              <option value="omia" ${f.flag === "omia" ? "selected" : ""}>OMIA inherited disorder</option>
              <option value="zoonotic" ${f.flag === "zoonotic" ? "selected" : ""}>Zoonotic</option>
              <option value="woah" ${f.flag === "woah" ? "selected" : ""}>WOAH listed disease</option>
              <option value="human" ${f.flag === "human" ? "selected" : ""}>Human MONDO analogue</option>
            </select>
          </div>
        </aside>

        <div class="list-panel">
          <div class="list-head">
            <div><strong>${fmt(filtered.length)}</strong> disease concepts</div>
            <div>Page ${f.page} / ${totalPages}</div>
          </div>
          <div class="record-list">
            ${slice.map((d) => `
              <div class="record-item ${selected && selected.id === d.id ? "selected" : ""}" data-select-dis="${esc(d.id)}">
                <div>
                  <div class="rec-title">${esc(d.name)}</div>
                  <div class="rec-meta">${esc(d.id)} · ${esc(d.organ_system)} · ${esc(d.category)}</div>
                  <div class="rec-sub">${d.species.slice(0, 5).map((s) => `<span class="badge">${esc(s)}</span>`).join(" ")} ${d.woah_listed ? `<span class="badge honey">WOAH</span>` : ""} ${d.is_zoonotic ? `<span class="badge rose">Zoonotic</span>` : ""}</div>
                </div>
                <div class="rec-right">
                  <div class="rec-count">${fmt(d.therapeutic_count)}</div>
                  <div class="rec-count-lbl">linked drugs</div>
                </div>
              </div>
            `).join("") || `<div class="loading-box">No disease concepts match these filters.</div>`}
          </div>
          <div class="pagination">
            <button class="pg-btn" id="dis-prev" ${f.page <= 1 ? "disabled" : ""}>← Prev</button>
            <span>Showing ${slice.length ? (f.page - 1) * PAGE_SIZE + 1 : 0}–${(f.page - 1) * PAGE_SIZE + slice.length} of ${fmt(filtered.length)}</span>
            <button class="pg-btn" id="dis-next" ${f.page >= totalPages ? "disabled" : ""}>Next →</button>
          </div>
        </div>

        <aside class="inspector">
          ${selected ? renderDiseaseInspector(selected) : `<div class="loading-box">Select a disease concept to inspect its species, ontology cross-links, and therapeutic evidence.</div>`}
        </aside>
      </div>
    `;

    const qInput = $("#dis-q");
    qInput.addEventListener("input", () => { f.q = qInput.value; f.page = 1; renderDiseases(root); $("#dis-q").focus(); const len = f.q.length; $("#dis-q").setSelectionRange(len, len); });
    $("#dis-organ").addEventListener("change", (e) => { f.organ = e.target.value; f.page = 1; renderDiseases(root); });
    $("#dis-cat").addEventListener("change", (e) => { f.cat = e.target.value; f.page = 1; renderDiseases(root); });
    $("#dis-gap").addEventListener("change", (e) => { f.gap = e.target.value; f.page = 1; renderDiseases(root); });
    $("#dis-flag").addEventListener("change", (e) => { f.flag = e.target.value; f.page = 1; renderDiseases(root); });
    $("#dis-reset").addEventListener("click", () => { Object.assign(f, { q: "", organ: "ALL", cat: "ALL", gap: "ALL", review: "ALL", flag: "ALL", page: 1 }); renderDiseases(root); });
    $("#dis-prev").addEventListener("click", () => { if (f.page > 1) { f.page--; renderDiseases(root); } });
    $("#dis-next").addEventListener("click", () => { if (f.page < totalPages) { f.page++; renderDiseases(root); } });

    root.querySelectorAll("[data-dis-chip]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const [k, v] = btn.dataset.disChip.split(":");
        f[k] = f[k] === v ? "ALL" : v;
        f.page = 1;
        renderDiseases(root);
      });
    });
    root.querySelectorAll("[data-select-dis]").forEach((el) => {
      el.addEventListener("click", () => { f.selectedId = el.dataset.selectDis; renderDiseases(root); });
    });
    root.querySelectorAll("[data-jump-thera]").forEach((el) => {
      el.addEventListener("click", () => { STATE.therapeutics.selectedId = el.dataset.jumpThera; setView("therapeutics"); });
    });
  }

  function renderDiseaseInspector(d) {
    const omiaLinks = (d.omia_ids || []).map((id) => {
      const code = id.replace("OMIA:", "");
      return `<a class="badge mineral" href="https://omia.org/${esc(code)}/" target="_blank" rel="noopener">${esc(id)} ↗</a>`;
    }).join(" ");

    return `
      <div class="insp-id">${esc(d.id)}</div>
      <div class="insp-title">${esc(d.name)}</div>
      <div class="badge-row">
        ${tierBadge(d.approval_status)}
        ${d.clinical_review_status === "reviewed" ? `<span class="badge mineral">Guideline reviewed</span>` : ""}
        ${d.woah_listed ? `<span class="badge honey">WOAH Listed</span>` : ""}
        ${d.is_zoonotic ? `<span class="badge rose">Zoonotic</span>` : ""}
      </div>

      ${d.definition ? `<div class="insp-section"><h4>About this condition</h4><p style="font-size:13px;color:var(--ink-secondary)">${esc(d.definition)}</p></div>` : ""}

      <div class="insp-section">
        <h4>Classification &amp; Crosswalks</h4>
        <table class="kv-table">
          <tr><td>Primary site</td><td>${esc(d.organ_system)}</td></tr>
          <tr><td>Category</td><td>${esc(d.category)}</td></tr>
          <tr><td>Species</td><td>${d.species.map((s) => `<span class="badge">${esc(s)}</span>`).join(" ")}</td></tr>
          ${d.human_analogue ? `<tr><td>Human analogue</td><td><a href="https://monarchinitiative.org/${esc(d.human_analogue.id)}" target="_blank" rel="noopener">${esc(d.human_analogue.name)} (${esc(d.human_analogue.id)}) ↗</a></td></tr>` : ""}
          ${omiaLinks ? `<tr><td>OMIA links</td><td>${omiaLinks}</td></tr>` : ""}
          <tr><td>MONDO source</td><td><a href="${esc(d.mondo_url)}" target="_blank" rel="noopener">${esc(d.id)} on Monarch Initiative ↗</a></td></tr>
          <tr><td>PubMed / VetEvidence</td><td><a href="https://pubmed.ncbi.nlm.nih.gov/?term=${encodeURIComponent(d.name + ' veterinary')}" target="_blank" rel="noopener">Search veterinary PubMed ↗</a></td></tr>
        </table>
      </div>

      <div class="insp-section">
        <h4>Linked therapeutics (${fmt(d.linked_therapeutics.length)})</h4>
        ${d.linked_therapeutics.length ? `
          <div class="mini-list">
            ${d.linked_therapeutics.map((lt) => `
              <div class="mini-card">
                <div class="mini-card-head">
                  <a href="#therapeutics" data-jump-thera="${esc(lt.id)}">${esc(lt.name)}</a>
                  ${tierBadge(lt.evidence_tier)}
                </div>
                <div style="margin-top:4px;color:var(--ink-muted)">
                  ${esc(lt.modality)} · Species: ${esc(lt.species.join(", "))} · Auth: ${esc(lt.jurisdictions.join(", "))}
                </div>
                ${(lt.sources || []).map((s) => `<div style="margin-top:3px"><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.label)} ↗</a></div>`).join("")}
              </div>
            `).join("")}
          </div>
        ` : `<div class="alert-box rose">No linked regulatory approval or reviewed guideline in the current public snapshot.</div>`}
      </div>
    `;
  }

  /* -----------------------------------------------------------------------
   * VIEW 4: THERAPEUTICS (3-COLUMN EXPLORER)
   * ----------------------------------------------------------------------- */
  function renderTherapeutics(root) {
    const all = STATE.data.therapeutics.therapeutics;
    const f = STATE.therapeutics;
    const q = f.q.trim().toLowerCase();
    const mods = [...new Set(all.map((t) => t.modality))].sort();

    const filtered = all.filter((t) => {
      if (!matchesSpeciesScope(t.species)) return false;
      if (f.jur !== "ALL" && !(t.active_jurisdictions || []).includes(f.jur)) return false;
      if (f.mod !== "ALL" && t.modality !== f.mod) return false;
      if (f.flag === "wsava" && !t.wsava_tier) return false;
      if (f.flag === "hpcia" && !t.antimicrobial_class) return false;
      if (f.flag === "cfr530" && !t.us_food_animal_prohibition) return false;
      if (f.flag === "human" && !t.human_approved) return false;
      if (f.flag === "mums" && !t.has_mums_or_conditional) return false;
      if (q) {
        const hay = `${t.name} ${t.id} ${t.unii || ""} ${(t.brands || []).join(" ")} ${(t.atcvet_codes || []).join(" ")}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    if (f.page > totalPages) f.page = totalPages;
    const slice = filtered.slice((f.page - 1) * PAGE_SIZE, f.page * PAGE_SIZE);
    const selected = filtered.find((t) => t.id === f.selectedId) || all.find((t) => t.id === f.selectedId) || slice[0] || null;
    if (selected) f.selectedId = selected.id;

    root.innerHTML = `
      <div class="search-bar">
        <input class="search-input" id="th-q" type="search" value="${esc(f.q)}" placeholder="Search therapeutic, brand, FDA UNII, or ATCvet code (e.g., meloxicam, pimobendan, fluralaner, QN02)…" />
      </div>
      <div class="chip-bar">
        <button class="chip ${f.jur === "US" ? "active" : ""}" data-th-chip="jur:US">US Active</button>
        <button class="chip ${f.jur === "EU" ? "active" : ""}" data-th-chip="jur:EU">EU EMA Active</button>
        <button class="chip ${f.jur === "UK" ? "active" : ""}" data-th-chip="jur:UK">UK VMD Active</button>
        <button class="chip ${f.flag === "wsava" ? "active" : ""}" data-th-chip="flag:wsava">WSAVA Essential</button>
        <button class="chip ${f.flag === "hpcia" ? "active" : ""}" data-th-chip="flag:hpcia">Antimicrobial Stewardship</button>
        <button class="chip ${f.flag === "cfr530" ? "active" : ""}" data-th-chip="flag:cfr530">21 CFR §530 Food-Animal Rule</button>
        <button class="chip ${f.flag === "mums" ? "active" : ""}" data-th-chip="flag:mums">MUMS / Conditional</button>
        <button class="chip ${f.flag === "human" ? "active" : ""}" data-th-chip="flag:human">Also Human FDA/EMA Approved</button>
      </div>

      <div class="explorer">
        <aside class="refine-panel">
          <div class="refine-head"><h3>Refine</h3><button class="btn-reset" id="th-reset">Reset</button></div>
          <div class="facet">
            <label for="th-jur">Active Jurisdiction</label>
            <select id="th-jur">
              <option value="ALL">All jurisdictions</option>
              <option value="US" ${f.jur === "US" ? "selected" : ""}>United States (FDA / USDA)</option>
              <option value="EU" ${f.jur === "EU" ? "selected" : ""}>European Union (EMA)</option>
              <option value="UK" ${f.jur === "UK" ? "selected" : ""}>United Kingdom (VMD)</option>
            </select>
          </div>
          <div class="facet">
            <label for="th-mod">Modality</label>
            <select id="th-mod"><option value="ALL">All modalities</option>${mods.map((m) => `<option value="${esc(m)}" ${f.mod === m ? "selected" : ""}>${esc(m)}</option>`).join("")}</select>
          </div>
          <div class="facet">
            <label for="th-flag">Stewardship &amp; Lists</label>
            <select id="th-flag">
              <option value="ALL">Any</option>
              <option value="wsava" ${f.flag === "wsava" ? "selected" : ""}>WSAVA Essential Medicine</option>
              <option value="hpcia" ${f.flag === "hpcia" ? "selected" : ""}>WHO/WOAH Antimicrobial Class</option>
              <option value="cfr530" ${f.flag === "cfr530" ? "selected" : ""}>21 CFR §530 Food-Animal Rule</option>
              <option value="mums" ${f.flag === "mums" ? "selected" : ""}>MUMS / Conditional</option>
              <option value="human" ${f.flag === "human" ? "selected" : ""}>Human FDA/EMA Approved</option>
            </select>
          </div>
        </aside>

        <div class="list-panel">
          <div class="list-head">
            <div><strong>${fmt(filtered.length)}</strong> therapeutic entities</div>
            <div>Page ${f.page} / ${totalPages}</div>
          </div>
          <div class="record-list">
            ${slice.map((t) => `
              <div class="record-item ${selected && selected.id === t.id ? "selected" : ""}" data-select-th="${esc(t.id)}">
                <div>
                  <div class="rec-title">${esc(t.name)}</div>
                  <div class="rec-meta">${esc(t.modality)}${t.unii ? ` · UNII:${esc(t.unii)}` : ""}${t.atcvet_codes.length ? ` · ${esc(t.atcvet_codes[0])}` : ""}</div>
                  <div class="rec-sub">
                    ${t.active_jurisdictions.map((j) => `<span class="badge sage">${esc(j)}</span>`).join(" ")}
                    ${t.wsava_tier ? `<span class="badge mineral">WSAVA ${esc(t.wsava_tier)}</span>` : ""}
                    ${t.antimicrobial_class ? `<span class="badge honey">${esc(t.antimicrobial_class)}</span>` : ""}
                    ${t.us_food_animal_prohibition ? `<span class="badge rose">§530</span>` : ""}
                  </div>
                </div>
                <div class="rec-right">
                  <div class="rec-count">${fmt(t.active_record_count)}</div>
                  <div class="rec-count-lbl">active products</div>
                </div>
              </div>
            `).join("") || `<div class="loading-box">No therapeutics match these filters.</div>`}
          </div>
          <div class="pagination">
            <button class="pg-btn" id="th-prev" ${f.page <= 1 ? "disabled" : ""}>← Prev</button>
            <span>Showing ${slice.length ? (f.page - 1) * PAGE_SIZE + 1 : 0}–${(f.page - 1) * PAGE_SIZE + slice.length} of ${fmt(filtered.length)}</span>
            <button class="pg-btn" id="th-next" ${f.page >= totalPages ? "disabled" : ""}>Next →</button>
          </div>
        </div>

        <aside class="inspector">
          ${selected ? renderTherapeuticInspector(selected) : `<div class="loading-box">Select a therapeutic entity to view its species approval matrix, stewardship class, and linked conditions.</div>`}
        </aside>
      </div>
    `;

    const qInput = $("#th-q");
    qInput.addEventListener("input", () => { f.q = qInput.value; f.page = 1; renderTherapeutics(root); $("#th-q").focus(); const len = f.q.length; $("#th-q").setSelectionRange(len, len); });
    $("#th-jur").addEventListener("change", (e) => { f.jur = e.target.value; f.page = 1; renderTherapeutics(root); });
    $("#th-mod").addEventListener("change", (e) => { f.mod = e.target.value; f.page = 1; renderTherapeutics(root); });
    $("#th-flag").addEventListener("change", (e) => { f.flag = e.target.value; f.page = 1; renderTherapeutics(root); });
    $("#th-reset").addEventListener("click", () => { Object.assign(f, { q: "", jur: "ALL", mod: "ALL", flag: "ALL", page: 1 }); renderTherapeutics(root); });
    $("#th-prev").addEventListener("click", () => { if (f.page > 1) { f.page--; renderTherapeutics(root); } });
    $("#th-next").addEventListener("click", () => { if (f.page < totalPages) { f.page++; renderTherapeutics(root); } });

    root.querySelectorAll("[data-th-chip]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const [k, v] = btn.dataset.thChip.split(":");
        f[k] = f[k] === v ? "ALL" : v;
        f.page = 1;
        renderTherapeutics(root);
      });
    });
    root.querySelectorAll("[data-select-th]").forEach((el) => {
      el.addEventListener("click", () => { f.selectedId = el.dataset.selectTh; renderTherapeutics(root); });
    });
    root.querySelectorAll("[data-jump-dis]").forEach((el) => {
      el.addEventListener("click", () => { STATE.diseases.selectedId = el.dataset.jumpDis; setView("diseases"); });
    });
  }

  function renderTherapeuticInspector(t) {
    const matrixEntries = Object.entries(t.species_approval_matrix || {});
    return `
      <div class="insp-id">${esc(t.id)}${t.unii ? ` · FDA UNII: ${esc(t.unii)}` : ""}</div>
      <div class="insp-title">${esc(t.name)}</div>
      <div class="badge-row">
        <span class="badge">${esc(t.modality)}</span>
        ${t.active_jurisdictions.map((j) => `<span class="badge sage">${esc(j)} Active</span>`).join(" ")}
        ${t.wsava_tier ? `<span class="badge mineral">WSAVA ${esc(t.wsava_tier)}</span>` : ""}
        ${t.human_approved ? `<span class="badge honey">Human FDA/EMA Approved</span>` : ""}
        ${t.has_mums_or_conditional ? `<span class="badge honey">MUMS / Conditional</span>` : ""}
      </div>

      ${t.us_food_animal_prohibition ? `<div class="alert-box rose"><strong>US Food-Animal Regulatory Rule:</strong> ${esc(t.us_food_animal_prohibition)}</div>` : ""}
      ${t.antimicrobial_class ? `<div class="alert-box honey"><strong>Antimicrobial Stewardship (${esc(t.antimicrobial_class)}):</strong> ${esc(t.antimicrobial_note)}</div>` : ""}

      <div class="insp-section">
        <h4>Species × Jurisdiction Approval Matrix</h4>
        ${matrixEntries.length ? `
          <table class="data-table">
            <thead><tr><th>Species</th><th>US</th><th>EU (EMA)</th><th>UK (VMD)</th></tr></thead>
            <tbody>
              ${matrixEntries.map(([sp, jurs]) => `
                <tr>
                  <td><strong>${esc(sp)}</strong></td>
                  <td>${jurs.includes("US") ? `<span class="badge sage">Active</span>` : "—"}</td>
                  <td>${jurs.includes("EU") ? `<span class="badge sage">Active</span>` : "—"}</td>
                  <td>${jurs.includes("UK") ? `<span class="badge sage">Active</span>` : "—"}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        ` : `<p style="font-size:12px;color:var(--ink-muted)">No active veterinary species authorization matched in US/EU/UK registries (often used extralabel from human formulations).</p>`}
      </div>

      <div class="insp-section">
        <h4>Identifiers &amp; Products</h4>
        <table class="kv-table">
          ${t.atcvet_codes.length ? `<tr><td>ATCvet</td><td class="mono">${esc(t.atcvet_codes.join(", "))}</td></tr>` : ""}
          ${t.brands.length ? `<tr><td>Sample brands</td><td>${esc(t.brands.slice(0, 8).join(" · "))}</td></tr>` : ""}
          <tr><td>Total records</td><td class="mono">${fmt(t.record_count)} (${fmt(t.active_record_count)} active)</td></tr>
          ${t.openfda_ae_reports ? `<tr><td>openFDA AE vol.</td><td class="mono">${fmt(t.openfda_ae_reports)} unadjusted reports</td></tr>` : ""}
        </table>
      </div>

      <div class="insp-section">
        <h4>Linked conditions (${fmt(t.linked_diseases.length)})</h4>
        ${t.linked_diseases.length ? `
          <div class="mini-list">
            ${t.linked_diseases.map((ld) => `
              <div class="mini-card">
                <div class="mini-card-head">
                  <a href="#diseases" data-jump-dis="${esc(ld.id)}">${esc(ld.name)}</a>
                  ${tierBadge(ld.evidence_tier)}
                </div>
                <div style="margin-top:3px;color:var(--ink-muted)">${esc(ld.organ_system)} · ${esc(ld.species.join(", "))}</div>
              </div>
            `).join("")}
          </div>
        ` : `<p style="font-size:12px;color:var(--ink-muted)">No normalized disease concept linked yet; inspect official regulatory labels below.</p>`}
      </div>

      ${t.sample_records.length ? `
        <div class="insp-section">
          <h4>Official regulatory records</h4>
          <div class="mini-list">
            ${t.sample_records.map((sr) => `
              <div class="mini-card">
                <div class="mini-card-head">
                  <span>${esc(sr.product_name || sr.id)}</span>
                  <span class="badge">${esc(sr.jurisdiction)} · ${esc(sr.status)}</span>
                </div>
                <div style="margin-top:3px"><a href="${esc(sr.url)}" target="_blank" rel="noopener">${esc(sr.authority)} (${esc(sr.id)}) ↗</a></div>
              </div>
            `).join("")}
          </div>
        </div>
      ` : ""}
    `;
  }

  /* -----------------------------------------------------------------------
   * VIEW 5: REGULATORY (12,000+ US/EU/UK RECORDS)
   * ----------------------------------------------------------------------- */
  function renderRegulatory(root) {
    const all = STATE.data.regulatory.records;
    const f = STATE.regulatory;
    const q = f.q.trim().toLowerCase();
    const cats = [...new Set(all.map((r) => r.cat))].sort();
    const mods = [...new Set(all.map((r) => r.mod))].sort();

    const filtered = all.filter((r) => {
      if (!matchesSpeciesScope(r.sp)) return false;
      if (f.jur !== "ALL" && r.j !== f.jur) return false;
      if (f.cat !== "ALL" && r.cat !== f.cat) return false;
      if (f.mod !== "ALL" && r.mod !== f.mod) return false;
      if (f.status === "active" && !r.act) return false;
      if (f.status === "inactive" && r.act) return false;
      if (f.status === "mums" && !r.mums) return false;
      if (q) {
        const hay = `${r.name} ${r.sub} ${r.id} ${r.spo} ${r.ind} ${r.atc}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    if (f.page > totalPages) f.page = totalPages;
    const slice = filtered.slice((f.page - 1) * PAGE_SIZE, f.page * PAGE_SIZE);
    const selected = filtered.find((r) => r.id === f.selectedId) || slice[0] || null;
    if (selected) f.selectedId = selected.id;

    root.innerHTML = `
      <div class="search-bar">
        <input class="search-input" id="reg-q" type="search" value="${esc(f.q)}" placeholder="Search medicine, active ingredient, sponsor, indication, NADA/EMA/VMD number…" />
      </div>
      <div class="chip-bar">
        <button class="chip ${f.jur === "US" ? "active" : ""}" data-reg-chip="jur:US">US (FDA / USDA)</button>
        <button class="chip ${f.jur === "EU" ? "active" : ""}" data-reg-chip="jur:EU">EU (EMA)</button>
        <button class="chip ${f.jur === "UK" ? "active" : ""}" data-reg-chip="jur:UK">UK (VMD)</button>
        <button class="chip ${f.status === "mums" ? "active" : ""}" data-reg-chip="status:mums">MUMS / Conditional</button>
        <button class="chip ${f.cat === "USDA CVB Biologics" ? "active" : ""}" data-reg-chip="cat:USDA CVB Biologics">USDA Vaccines &amp; Biologics</button>
        <button class="chip ${f.cat === "EMA Centrally Authorised" ? "active" : ""}" data-reg-chip="cat:EMA Centrally Authorised">EMA Veterinary</button>
        <button class="chip ${f.cat === "UK VMD PID" ? "active" : ""}" data-reg-chip="cat:UK VMD PID">UK VMD Products</button>
      </div>

      <div class="explorer">
        <aside class="refine-panel">
          <div class="refine-head"><h3>Refine</h3><button class="btn-reset" id="reg-reset">Reset</button></div>
          <div class="facet">
            <label for="reg-jur">Jurisdiction</label>
            <select id="reg-jur">
              <option value="ALL">All (US · EU · UK)</option>
              <option value="US" ${f.jur === "US" ? "selected" : ""}>United States</option>
              <option value="EU" ${f.jur === "EU" ? "selected" : ""}>European Union</option>
              <option value="UK" ${f.jur === "UK" ? "selected" : ""}>United Kingdom</option>
            </select>
          </div>
          <div class="facet">
            <label for="reg-cat">Regulatory catalog</label>
            <select id="reg-cat"><option value="ALL">All catalogs</option>${cats.map((c) => `<option value="${esc(c)}" ${f.cat === c ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>
          </div>
          <div class="facet">
            <label for="reg-status">Source status</label>
            <select id="reg-status">
              <option value="ALL">All statuses</option>
              <option value="active" ${f.status === "active" ? "selected" : ""}>Active / Authorised</option>
              <option value="inactive" ${f.status === "inactive" ? "selected" : ""}>Expired / Withdrawn</option>
              <option value="mums" ${f.status === "mums" ? "selected" : ""}>MUMS / Conditional</option>
            </select>
          </div>
          <div class="facet">
            <label for="reg-mod">Modality</label>
            <select id="reg-mod"><option value="ALL">All modalities</option>${mods.map((m) => `<option value="${esc(m)}" ${f.mod === m ? "selected" : ""}>${esc(m)}</option>`).join("")}</select>
          </div>
        </aside>

        <div class="list-panel">
          <div class="list-head">
            <div><strong>${fmt(filtered.length)}</strong> regulatory records</div>
            <div>Page ${f.page} / ${totalPages}</div>
          </div>
          <div class="record-list">
            ${slice.map((r) => `
              <div class="record-item ${selected && selected.id === r.id ? "selected" : ""}" data-select-reg="${esc(r.id)}">
                <div>
                  <div class="rec-title">${esc(r.name)}</div>
                  <div class="rec-sub">${esc(r.sub)} · ${esc(r.cat)}</div>
                  <div class="rec-meta">${esc(r.sp.slice(0, 4).join(", "))}</div>
                </div>
                <div class="rec-right">
                  <span class="badge ${r.act ? "sage" : "rose"}">${esc(r.st)}</span>
                </div>
              </div>
            `).join("") || `<div class="loading-box">No regulatory records match these filters.</div>`}
          </div>
          <div class="pagination">
            <button class="pg-btn" id="reg-prev" ${f.page <= 1 ? "disabled" : ""}>← Prev</button>
            <span>Showing ${slice.length ? (f.page - 1) * PAGE_SIZE + 1 : 0}–${(f.page - 1) * PAGE_SIZE + slice.length} of ${fmt(filtered.length)}</span>
            <button class="pg-btn" id="reg-next" ${f.page >= totalPages ? "disabled" : ""}>Next →</button>
          </div>
        </div>

        <aside class="inspector">
          ${selected ? `
            <div class="insp-id">${esc(selected.id)}</div>
            <div class="insp-title">${esc(selected.name)}</div>
            <div class="badge-row">
              <span class="badge mineral">${esc(selected.j)} · ${esc(selected.auth)}</span>
              <span class="badge ${selected.act ? "sage" : "rose"}">${esc(selected.st)}</span>
              <span class="badge">${esc(selected.mod)}</span>
              ${selected.mums ? `<span class="badge honey">MUMS / Conditional</span>` : ""}
            </div>
            <div class="insp-section">
              <h4>Regulatory metadata</h4>
              <table class="kv-table">
                <tr><td>Catalog</td><td>${esc(selected.cat)}</td></tr>
                <tr><td>Active substance</td><td>${esc(selected.sub || "—")}</td></tr>
                <tr><td>Target species</td><td>${selected.sp.map((s) => `<span class="badge">${esc(s)}</span>`).join(" ")}</td></tr>
                <tr><td>Holder / Sponsor</td><td>${esc(selected.spo || "—")}</td></tr>
                ${selected.atc ? `<tr><td>ATCvet</td><td class="mono">${esc(selected.atc)}</td></tr>` : ""}
                ${selected.grp ? `<tr><td>Group</td><td>${esc(selected.grp)}</td></tr>` : ""}
                ${selected.dt ? `<tr><td>Date</td><td class="mono">${esc(selected.dt)}</td></tr>` : ""}
                <tr><td>Official source</td><td><a href="${esc(selected.url)}" target="_blank" rel="noopener">Open official record / SPC ↗</a></td></tr>
              </table>
            </div>
            ${selected.ind ? `<div class="insp-section"><h4>Labeled indication / summary</h4><p style="font-size:13px;color:var(--ink-secondary)">${esc(selected.ind)}</p></div>` : ""}
          ` : `<div class="loading-box">Select a regulatory record to inspect its classification and official source link.</div>`}
        </aside>
      </div>
    `;

    const qInput = $("#reg-q");
    qInput.addEventListener("input", () => { f.q = qInput.value; f.page = 1; renderRegulatory(root); $("#reg-q").focus(); const len = f.q.length; $("#reg-q").setSelectionRange(len, len); });
    $("#reg-jur").addEventListener("change", (e) => { f.jur = e.target.value; f.page = 1; renderRegulatory(root); });
    $("#reg-cat").addEventListener("change", (e) => { f.cat = e.target.value; f.page = 1; renderRegulatory(root); });
    $("#reg-status").addEventListener("change", (e) => { f.status = e.target.value; f.page = 1; renderRegulatory(root); });
    $("#reg-mod").addEventListener("change", (e) => { f.mod = e.target.value; f.page = 1; renderRegulatory(root); });
    $("#reg-reset").addEventListener("click", () => { Object.assign(f, { q: "", jur: "ALL", cat: "ALL", status: "ALL", mod: "ALL", page: 1 }); renderRegulatory(root); });
    $("#reg-prev").addEventListener("click", () => { if (f.page > 1) { f.page--; renderRegulatory(root); } });
    $("#reg-next").addEventListener("click", () => { if (f.page < totalPages) { f.page++; renderRegulatory(root); } });
    root.querySelectorAll("[data-reg-chip]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const [k, v] = btn.dataset.regChip.split(":");
        f[k] = f[k] === v ? "ALL" : v;
        f.page = 1;
        renderRegulatory(root);
      });
    });
    root.querySelectorAll("[data-select-reg]").forEach((el) => {
      el.addEventListener("click", () => { f.selectedId = el.dataset.selectReg; renderRegulatory(root); });
    });
  }

  /* -----------------------------------------------------------------------
   * VIEW 6: ESSENTIAL MEDICINES (WSAVA + STEWARDSHIP)
   * ----------------------------------------------------------------------- */
  function renderEssential(root) {
    const entries = STATE.data.essential.entries;
    const f = STATE.essential;
    const q = f.q.trim().toLowerCase();
    const cats = [...new Set(entries.map((e) => e.category))].sort();

    const filtered = entries.filter((e) => {
      if (!matchesSpeciesScope(e.species)) return false;
      if (f.tier !== "ALL" && e.tier !== f.tier) return false;
      if (f.cat !== "ALL" && e.category !== f.cat) return false;
      if (f.jur === "MISSING_US" && e.active_jurisdictions.includes("US")) return false;
      if (f.jur === "HPCIA" && !e.antimicrobial_class) return false;
      if (q && !`${e.name} ${e.category} ${e.clinical_role}`.toLowerCase().includes(q)) return false;
      return true;
    });

    root.innerHTML = `
      <div class="section-head">
        <div class="section-kicker">WSAVA Therapeutics Guidelines Group · Cross-Joined with US / EU / UK Approvals</div>
        <h2>Essential veterinary medicines</h2>
        <p>${fmt(entries.length)} essential medicines for cats and dogs mapped against live US, EU, and UK regulatory authorizations and WHO/WOAH antimicrobial stewardship classes. <a href="https://wsava.org/global-guidelines/essential-medicines-list/" target="_blank" rel="noopener">Official WSAVA List ↗</a></p>
      </div>

      <div class="search-bar">
        <input class="search-input" id="em-q" type="search" value="${esc(f.q)}" placeholder="Filter essential medicines by name, class, or clinical role…" />
      </div>
      <div class="chip-bar">
        <button class="chip ${f.tier === "Core" ? "active" : ""}" data-em-chip="tier:Core">Core</button>
        <button class="chip ${f.tier === "Complementary" ? "active" : ""}" data-em-chip="tier:Complementary">Complementary</button>
        <button class="chip ${f.jur === "MISSING_US" ? "active" : ""}" data-em-chip="jur:MISSING_US">No US veterinary label (Extralabel / Human)</button>
        <button class="chip ${f.jur === "HPCIA" ? "active" : ""}" data-em-chip="jur:HPCIA">Antimicrobial Stewardship</button>
        <select id="em-cat" style="padding:6px 10px;border-radius:8px;border:1px solid var(--border);background:var(--paper-raised);font-size:12px">
          <option value="ALL">All therapeutic classes</option>
          ${cats.map((c) => `<option value="${esc(c)}" ${f.cat === c ? "selected" : ""}>${esc(c)}</option>`).join("")}
        </select>
      </div>

      <div class="card">
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>Medicine</th><th>Tier</th><th>Class</th><th>Species</th><th>Clinical role</th><th>Vet approvals (US/EU/UK)</th><th>Stewardship / ELDU</th></tr>
            </thead>
            <tbody>
              ${filtered.map((e) => `
                <tr class="${e.therapeutic_id ? "clickable" : ""}" ${e.therapeutic_id ? `data-jump-thera="${esc(e.therapeutic_id)}"` : ""}>
                  <td><strong>${esc(e.name)}</strong></td>
                  <td><span class="badge ${e.tier === "Core" ? "mineral" : ""}">${esc(e.tier)}</span></td>
                  <td>${esc(e.category)}</td>
                  <td>${e.species.map((s) => `<span class="badge">${esc(s)}</span>`).join(" ")}</td>
                  <td style="color:var(--ink-secondary)">${esc(e.clinical_role)}</td>
                  <td>
                    ${e.active_jurisdictions.length ? e.active_jurisdictions.map((j) => `<span class="badge sage">${esc(j)}</span>`).join(" ") : `<span class="badge honey">Extralabel / Human</span>`}
                  </td>
                  <td>
                    ${e.antimicrobial_class ? `<span class="badge honey">${esc(e.antimicrobial_class)}</span>` : ""}
                    ${e.us_food_animal_prohibition ? `<span class="badge rose">§530</span>` : ""}
                    ${e.human_approved ? `<span class="badge">Human FDA/EMA</span>` : ""}
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;

    const qInput = $("#em-q");
    qInput.addEventListener("input", () => { f.q = qInput.value; renderEssential(root); $("#em-q").focus(); const len = f.q.length; $("#em-q").setSelectionRange(len, len); });
    $("#em-cat").addEventListener("change", (e) => { f.cat = e.target.value; renderEssential(root); });
    root.querySelectorAll("[data-em-chip]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const [k, v] = btn.dataset.emChip.split(":");
        f[k] = f[k] === v ? "ALL" : v;
        renderEssential(root);
      });
    });
    root.querySelectorAll("[data-jump-thera]").forEach((el) => {
      el.addEventListener("click", () => { STATE.therapeutics.selectedId = el.dataset.jumpThera; setView("therapeutics"); });
    });
  }

  /* -----------------------------------------------------------------------
   * VIEW 7: WORLD & ZOONOSES (WOAH LISTED + ZOONOTIC SPILLOVER)
   * ----------------------------------------------------------------------- */
  function renderWorld(root) {
    const diseases = STATE.data.diseases.diseases.filter((d) => matchesSpeciesScope(d.species) && (d.woah_listed || d.is_zoonotic));
    root.innerHTML = `
      <div class="section-head">
        <div class="section-kicker">Global Animal Health &amp; One Health · WOAH Listed Diseases &amp; Zoonoses</div>
        <h2>Notifiable animal diseases &amp; zoonotic threats (${fmt(diseases.length)})</h2>
        <p>Terrestrial, aquatic, pollinator, and zoonotic diseases tracked across companion animals, livestock, and wildlife. <a href="https://www.woah.org/en/what-we-do/animal-health-and-welfare/animal-diseases/" target="_blank" rel="noopener">WOAH Disease Reference ↗</a></p>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Disease</th><th>Flags</th><th>Species</th><th>Category</th><th>Evidence status</th><th class="num">Linked therapeutics</th></tr></thead>
            <tbody>
              ${diseases.map((d) => `
                <tr class="clickable" data-jump-dis="${esc(d.id)}">
                  <td><strong>${esc(d.name)}</strong><div class="mono" style="color:var(--ink-muted)">${esc(d.id)}</div></td>
                  <td>${d.woah_listed ? `<span class="badge honey">WOAH</span>` : ""} ${d.is_zoonotic ? `<span class="badge rose">Zoonotic</span>` : ""}</td>
                  <td>${d.species.map((s) => `<span class="badge">${esc(s)}</span>`).join(" ")}</td>
                  <td>${esc(d.category)}</td>
                  <td>${tierBadge(d.approval_status)}</td>
                  <td class="num">${fmt(d.therapeutic_count)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
    root.querySelectorAll("[data-jump-dis]").forEach((el) => {
      el.addEventListener("click", () => { STATE.diseases.selectedId = el.dataset.jumpDis; setView("diseases"); });
    });
  }

  /* -----------------------------------------------------------------------
   * VIEW 8: COMPARATIVE / ONE HEALTH
   * ----------------------------------------------------------------------- */
  function renderComparative(root) {
    const comp = STATE.data.diseases.diseases.filter((d) => matchesSpeciesScope(d.species) && d.human_analogue);
    root.innerHTML = `
      <div class="section-head">
        <div class="section-kicker">Comparative Medicine &amp; Translational R&amp;D</div>
        <h2>Animal diseases with human MONDO counterparts (${fmt(comp.length)})</h2>
        <p>Spontaneous animal models and shared cross-species conditions — connecting veterinary disease burden to human translational medicine and longevity/healthspan research.</p>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Animal disease (MONDO)</th><th>Species</th><th>Human MONDO counterpart</th><th>OMIA</th><th>Vet approval status</th></tr></thead>
            <tbody>
              ${comp.slice(0, 200).map((d) => `
                <tr class="clickable" data-jump-dis="${esc(d.id)}">
                  <td><strong>${esc(d.name)}</strong><div class="mono" style="color:var(--ink-muted)">${esc(d.id)}</div></td>
                  <td>${d.species.slice(0, 4).map((s) => `<span class="badge">${esc(s)}</span>`).join(" ")}</td>
                  <td><a href="https://monarchinitiative.org/${esc(d.human_analogue.id)}" target="_blank" rel="noopener">${esc(d.human_analogue.name)} (${esc(d.human_analogue.id)}) ↗</a></td>
                  <td class="mono">${esc((d.omia_ids || []).slice(0, 2).join(", ") || "—")}</td>
                  <td>${tierBadge(d.approval_status)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
          ${comp.length > 200 ? `<p style="margin-top:10px;font-size:12px;color:var(--ink-muted)">Showing top 200 of ${fmt(comp.length)} comparative diseases. Use the Diseases view with the "Has human analogue" filter to search all.</p>` : ""}
        </div>
      </div>
    `;
    root.querySelectorAll("[data-jump-dis]").forEach((el) => {
      el.addEventListener("click", () => { STATE.diseases.selectedId = el.dataset.jumpDis; setView("diseases"); });
    });
  }

  /* -----------------------------------------------------------------------
   * VIEW 9: TAXONOMY MAP & PROVENANCE MANIFEST
   * ----------------------------------------------------------------------- */
  function renderTaxonomy(root) {
    const tax = STATE.data.taxonomy;
    const summary = STATE.data.summary;
    const cov = tax.ontology_coverage;

    root.innerHTML = `
      <div class="section-head">
        <div class="section-kicker">Ontology Crosswalk &amp; Build Provenance</div>
        <h2>Taxonomy map &amp; verified source manifest</h2>
        <p>Every automated upstream download is SHA-256 hashed in <a href="manifest.json" target="_blank" rel="noopener">atlas/manifest.json</a>. Unavailable sources are declared explicitly rather than silently omitted.</p>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-title">Ontology &amp; Identifier Coverage</div>
          <div class="card-sub">Crosswalk density across the compiled public Atlas.</div>
          <table class="kv-table">
            <tr><td>MONDO animal diseases</td><td class="num">${fmt(cov.mondo_concepts)}</td></tr>
            <tr><td>With OMIA genetic xrefs</td><td class="num">${fmt(cov.with_omia_xref)}</td></tr>
            <tr><td>With human MONDO analogue</td><td class="num">${fmt(cov.with_human_analogue)}</td></tr>
            <tr><td>With VeNom cross-references</td><td class="num">${fmt(cov.with_venom_xref)}</td></tr>
            <tr><td>With ICD-10 / ICD-11 xrefs</td><td class="num">${fmt(cov.with_icd_xref)}</td></tr>
            <tr><td>WOAH listed / Zoonotic</td><td class="num">${fmt(cov.woah_listed)} / ${fmt(cov.zoonotic)}</td></tr>
            <tr><td>Therapeutics with FDA UNII</td><td class="num">${fmt(cov.therapeutics_with_unii)}</td></tr>
            <tr><td>Therapeutics with ATCvet</td><td class="num">${fmt(cov.therapeutics_with_atcvet)}</td></tr>
            <tr><td>Also human FDA/EMA approved</td><td class="num">${fmt(cov.therapeutics_with_human_approval)}</td></tr>
            <tr><td>21 CFR §530 food-animal rules</td><td class="num">${fmt(cov.therapeutics_with_530_prohibition)}</td></tr>
          </table>
        </div>

        <div class="card">
          <div class="card-title">Downloadable Open JSON Shards</div>
          <div class="card-sub">Direct machine-readable data endpoints hosted on GitHub Pages.</div>
          <div class="mini-list">
            ${["summary.json", "species.json", "diseases.json", "therapeutics.json", "regulatory.json", "essential_medicines.json", "taxonomy_map.json"].map((fn) => `
              <div class="mini-card"><a class="mono" href="data/${fn}" target="_blank" rel="noopener">atlas/data/${fn} ↗</a></div>
            `).join("")}
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-title">Automated Upstream Source Manifest</div>
        <div class="card-sub">Live provenance log from <code>atlas/manifest.json</code> (built ${esc((summary.built_at || "").slice(0, 19).replace("T", " "))} UTC).</div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Source</th><th>Jurisdiction</th><th>Status</th><th>License</th><th class="num">Bytes</th><th>SHA-256 (prefix)</th></tr></thead>
            <tbody>
              ${(summary.sources || []).map((s) => `
                <tr>
                  <td><a href="${esc(s.url)}" target="_blank" rel="noopener"><strong>${esc(s.name)}</strong> ↗</a>${s.error ? `<div style="font-size:11px;color:var(--rose-ink)">${esc(s.error)}</div>` : ""}</td>
                  <td><span class="badge">${esc(s.jurisdiction)}</span></td>
                  <td><span class="badge ${s.status === "ok" || s.status === "cached" ? "sage" : "rose"}">${esc(s.status)}</span></td>
                  <td style="font-size:11.5px;color:var(--ink-secondary)">${esc(s.license)}</td>
                  <td class="num">${s.bytes ? fmt(s.bytes) : "—"}</td>
                  <td class="mono">${s.sha256 ? esc(s.sha256.slice(0, 12)) : "—"}</td>
                </tr>
              `).join("")}
              ${(summary.reference_sources || []).map((s) => `
                <tr>
                  <td><a href="${esc(s.url)}" target="_blank" rel="noopener"><strong>${esc(s.name)}</strong> ↗</a></td>
                  <td><span class="badge">${esc(s.jurisdiction)}</span></td>
                  <td><span class="badge mineral">${esc(s.status)}</span></td>
                  <td style="font-size:11.5px;color:var(--ink-secondary)">${esc(s.license)}</td>
                  <td class="num">ref</td>
                  <td class="mono">structured</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  function setGlobalSpecies(spId) {
    STATE.speciesScope = spId;
    $$(".scope-pill").forEach((p) => {
      const match = p.dataset.species === spId || (spId !== "ALL" && p.dataset.species === "EXOTIC_AQUATIC" && EXOTIC_AQUATIC_SET.has(spId));
      p.classList.toggle("active", match);
    });
    STATE.diseases.page = 1;
    STATE.therapeutics.page = 1;
    STATE.regulatory.page = 1;
    updateKPIs();
    renderView();
  }

  async function init() {
    $$(".nav-btn").forEach((btn) => btn.addEventListener("click", () => setView(btn.dataset.view)));
    $(".brand").addEventListener("click", (e) => { e.preventDefault(); setView("outlook"); });
    $$(".scope-pill").forEach((pill) => pill.addEventListener("click", () => setGlobalSpecies(pill.dataset.species)));
    $$("[data-jump-view]").forEach((btn) => btn.addEventListener("click", () => setView(btn.dataset.jumpView)));
    $$("[data-gap-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        STATE.diseases.gap = btn.dataset.gapFilter;
        STATE.diseases.review = "ALL";
        STATE.diseases.page = 1;
        setView("diseases");
      });
    });
    $$("[data-review-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        STATE.diseases.review = btn.dataset.reviewFilter;
        STATE.diseases.gap = "ALL";
        STATE.diseases.page = 1;
        setView("diseases");
      });
    });

    await ensureCoreData();
    updateKPIs();
    const initial = (location.hash || "#outlook").replace("#", "");
    const validViews = new Set(["outlook", "species", "diseases", "therapeutics", "regulatory", "essential", "world", "comparative", "taxonomy"]);
    setView(validViews.has(initial) ? initial : "outlook", false);
  }

  init().catch((err) => {
    $("#view-root").innerHTML = `<div class="loading-box">Failed to initialize Animal Disease Atlas: ${esc(err.message)}</div>`;
  });
})();

const $ = (q) => document.querySelector(q);
const html = (v) =>
  String(v ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const fmt = (x) =>
  new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(x);
const money = (x) => D.currency + " " + fmt(x);
const options = (values, selected) =>
  values
    .map(
      ([v, label]) =>
        '<option value="' +
        html(v) +
        '" ' +
        (v === selected ? "selected" : "") +
        ">" +
        html(label) +
        "</option>",
    )
    .join("");
const clone = (x) => JSON.parse(JSON.stringify(x));
let D,
  fit,
  base,
  trial,
  scope = null,
  all,
  byId,
  waiting = false;
let citations = [];
async function api(path, body) {
  const r = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  if (!r.ok)
    throw Error((await r.json()).error || "Could not load that report.");
  return r.json();
}
function cite(ids, label = "Inspect listings") {
  if (!ids.length) return "";
  const idx = citations.push(ids) - 1;
  return (
    '<button type="button" class="link" data-cite="' +
    idx +
    '">' +
    html(label) +
    " (" +
    ids.length +
    ")</button>"
  );
}
function openSources(ids) {
  $("#evidence").innerHTML = ids
    .map((id) => {
      const r = byId.get(id);
      return (
        "<article><b>" +
        html(r.title) +
        "</b><p>" +
        html([r.company, r.location].filter(Boolean).join(" · ")) +
        "</p><small>" +
        html(r.skills.join(" · ") || "No skills extracted") +
        "</small><p>" +
        html(r.description) +
        "</p><small>" +
        html(
          [
            r.mode,
            r.level,
            r.pay ? money(r.pay) + " midpoint" : "No usable pay",
          ].join(" · "),
        ) +
        "</small><br>" +
        (/^https?:\/\//i.test(r.url)
          ? '<a href="' +
            html(r.url) +
            '" target="_blank" rel="noopener noreferrer">Open original listing ↗</a>'
          : "") +
        "</article>"
      );
    })
    .join("");
  $("#drawer").showModal();
  $("#drawer").scrollTop = 0;
}
$("#drawer button").onclick = () => $("#drawer").close();
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-cite]");
  if (el) openSources(citations[+el.dataset.cite]);
});
function goto(tab) {
  location.hash = tab;
}
function show() {
  if (!D) return;
  const tabs = [...document.querySelectorAll("[data-tab]")];
  const key = tabs.some((t) => t.dataset.tab === location.hash.slice(1))
    ? location.hash.slice(1)
    : "fit";
  for (const t of tabs) {
    const on = t.dataset.tab === key;
    t.setAttribute("aria-pressed", String(on));
    $("#" + t.dataset.tab).hidden = !on;
    t.onclick = () => goto(t.dataset.tab);
  }
  if (key === "fit") controls($("#controls"), fit, score);
  if (key === "compare") controls($("#alternatives"), trial, delta);
  if (key === "graph") graph();
  if (typeof window.scrollTo === "function" && window.scrollY > 200)
    window.scrollTo({ top: 100 });
}
window.onhashchange = show;
async function init() {
  const runs = await api("explore");
  if (!runs.length)
    throw Error(
      "Complete a search to unlock the explorer. Start from Research.",
    );
  const id = new URLSearchParams(location.search).get("run") || runs[0].id;
  if (!runs.some((r) => r.id === id))
    throw Error("Unknown report. Choose one from History.");
  $("#marketPicker").innerHTML = options(
    runs.map((r) => [
      r.id,
      (r.target?.title_variants?.[0] || r.request.role) +
        " · " +
        (r.target?.location || r.request.location) +
        " · " +
        new Date(r.created).toLocaleDateString(),
    ]),
    id,
  );
  $("#marketPicker").onchange = (e) => {
    location.href = "/explore.html?run=" + e.target.value + location.hash;
  };
  $("#brief").href = runs.find((r) => r.id === id).bundled
    ? "/api/explore/" + id + "/brief"
    : "/#run/" + id;
  D = await api("explore/" + id);
  byId = new Map(D.rows.map((r) => [r.id, r]));
  all = D.rows.map((r) => r.id);
  $("#heading").textContent = D.title;
  $("#meta").textContent =
    D.location +
    "  ·  " +
    all.length +
    " relevant ads  ·  " +
    D.pay.n +
    " usable salaries";
  document.title = D.title + " · Scout Explorer";
  fit = {
    budget: D.pay.n >= 3 ? D.pay.median : null,
    level: "",
    mode: "",
    skills: [],
  };
  base = clone(fit);
  trial = clone(fit);
  $("#workspace").hidden = false;
  const pairs = Object.entries(D.skills).map(([s, n]) => [s, s + " · " + n]);
  $("#focus").innerHTML = options(pairs, D.links[0]?.a || pairs[0]?.[0]);
  $("#focus").onchange = $("#minimum").onchange = () => graph();
  initChat();
  show();
}
function controls(box, s, update) {
  const comparing = box.id === "alternatives";
  const max =
    Math.max(1, ...D.rows.map((r) => r.pay || 0), s.budget || 0) * 1.5;
  const paid = D.pay.n > 0;
  box.innerHTML =
    '<div class="row"><h3>' +
    (comparing ? "Alternative offer" : "Your offer") +
    '</h3><button class="link" id="' +
    box.id +
    'Reset">Reset</button></div>' +
    "<label>Annual budget · " +
    html(D.currency) +
    '<input type="number" min="0" step="any" placeholder="Any budget" ' +
    (!paid ? "disabled" : "") +
    ' value="' +
    (s.budget ?? "") +
    '"></label>' +
    (paid
      ? '<input type="range" aria-label="Adjust annual budget" min="0" max="' +
        Math.ceil(max) +
        '" step="1" value="' +
        (s.budget ?? 0) +
        '"><div class="row"><button class="link clear">Ignore pay</button><small>' +
        (D.pay.n >= 3
          ? "Median " + money(D.pay.median)
          : "Fewer than three disclosures") +
        "</small></div>"
      : "<small>No usable salaries. Pay is excluded.</small>") +
    '<div class="grid"><label>Seniority<select name="level">' +
    options(
      [
        ["", "Any level"],
        ...["intern", "junior", "mid", "senior", "lead"].map((v) => [
          v,
          v[0].toUpperCase() + v.slice(1),
        ]),
      ],
      s.level,
    ) +
    '</select></label><label>Work mode<select name="mode">' +
    options(
      [["", "Any mode"], ...["Remote", "Hybrid", "On-site"].map((v) => [v, v])],
      s.mode,
    ) +
    "</select></label></div>" +
    '<label>Listing location<select name="location">' +
    options(
      [
        ["", "Entire search area"],
        ...Array.from(new Set(D.rows.map((r) => r.location).filter(Boolean)))
          .sort()
          .map((x) => [x, x]),
      ],
      s.location || "",
    ) +
    "</select></label>" +
    '<h3>Required skills</h3><small>All selected skills must appear together.</small><div class="chips">' +
    (Object.entries(D.skills)
      .map(
        ([k, n]) =>
          '<button aria-pressed="' +
          s.skills.includes(k) +
          '" data-skill="' +
          html(k) +
          '">' +
          html(k) +
          " · " +
          n +
          "</button>",
      )
      .join("") || "No skills were extracted.") +
    "</div>";
  const budget = box.querySelector("[type=number]"),
    slider = box.querySelector("[type=range]");
  budget.oninput = () => {
    budget.setCustomValidity("");
    if (!budget.validity.valid || budget.valueAsNumber > 1e12) {
      budget.setCustomValidity(
        "Use a positive number up to one trillion, zero, or leave blank.",
      );
      budget.reportValidity();
      return;
    }
    s.budget = budget.value === "" ? null : +budget.value;
    slider.max = Math.max(max, s.budget || 0);
    slider.value = s.budget ?? 0;
    update();
  };
  if (slider) {
    slider.oninput = () => {
      s.budget = +slider.value;
      budget.value = s.budget;
      update();
    };
    box.querySelector(".clear").onclick = () => {
      budget.value = "";
      budget.oninput();
    };
  }
  box.querySelectorAll("select").forEach(
    (el) =>
      (el.onchange = () => {
        s[el.name] = el.value;
        update();
      }),
  );
  box.querySelectorAll("[data-skill]").forEach(
    (el) =>
      (el.onclick = () => {
        const skill = el.dataset.skill;
        s.skills = s.skills.includes(skill)
          ? s.skills.filter((k) => k !== skill)
          : [...s.skills, skill];
        el.setAttribute("aria-pressed", String(s.skills.includes(skill)));
        update();
      }),
  );
  $("#" + box.id + "Reset").onclick = () => {
    if (comparing) trial = clone(base);
    else fit = { budget: null, skills: [], mode: "", level: "" };
    show();
  };
  update();
}
function bar(m) {
  return (
    '<div class="segments"><span style="width:' +
    m.rate +
    '%"></span><span style="width:' +
    (m.no.length / all.length) * 100 +
    '%"></span></div><div class="legend">' +
    ["yes", "no", "unknown"]
      .map(
        (key, i) =>
          "<div><b>" +
          m[key].length +
          "</b>" +
          ["Aligned", "Outside", "Unknown"][i] +
          "</div>",
      )
      .join("") +
    '</div><div class="chips">' +
    cite(m.yes, "Aligned") +
    cite(m.no, "Outside") +
    cite(m.unknown, "Unknown") +
    "</div>"
  );
}
function summary(s) {
  return html(
    [
      s.budget === null ? "Any budget" : money(s.budget),
      s.level || "Any level",
      s.mode || "Any mode",
      s.location || "Entire area",
      ...s.skills,
    ].join(" · "),
  );
}
function score() {
  const m = measure(D.rows, fit);
  const factors = Object.entries(m.factors);
  const limited = factors.some(([, v]) => v.known < 10);
  $("#score").innerHTML =
    '<div class="dark"><div class="eyebrow">Observed alignment</div><div class="big">' +
    (factors.length ? fmt(m.rate) + "%" : "All ads") +
    "</div><p>" +
    m.yes.length +
    " of " +
    all.length +
    " listings meet every active filter.</p>" +
    bar(m) +
    '</div><div class="box"><h3>Evidence by constraint</h3>' +
    (factors
      .map(
        ([k, v]) =>
          '<div class="stat"><span>' +
          html(k) +
          "</span><b>" +
          v.yes +
          " of " +
          v.known +
          " known</b></div>",
      )
      .join("") || "<p>Select a skill or adjust your offer to start.</p>") +
    (limited
      ? '<p class="caution">Thin evidence · At least one filter has fewer than 10 known values.</p>'
      : "") +
    '<details><summary>How to read the result</summary>Annual budget must cover the disclosed midpoint. Seniority and workplace are extracted labels. A missing skill list, level, mode or pay stays unknown unless a different filter fails. A skill not listed among extracted terms falls outside the mention filter. The denominator includes every relevant ad.</details><button class="primary" id="pin">Compare a change →</button></div>';
  $("#pin").onclick = () => {
    base = clone(fit);
    trial = clone(fit);
    goto("compare");
  };
}
function delta() {
  const a = measure(D.rows, base),
    b = measure(D.rows, trial);
  const gains = b.yes.filter((id) => !a.yes.includes(id)),
    losses = a.yes.filter((id) => !b.yes.includes(id));
  const diff = b.yes.length - a.yes.length;
  const actions = [
    [
      "Use current feasibility settings",
      () => {
        base = clone(fit);
        trial = clone(fit);
      },
    ],
  ];
  if (base.budget > 0)
    actions.push([
      "Raise baseline budget 20%",
      () => {
        trial.budget = +(base.budget * 1.2).toFixed(2);
      },
    ]);
  if (trial.skills.length)
    actions.push([
      "Remove skill constraints",
      () => {
        trial.skills = [];
      },
    ]);
  actions.push([
    "Pin alternative as baseline",
    () => {
      base = clone(trial);
    },
  ]);
  $("#delta").innerHTML =
    '<div class="dark"><div class="eyebrow">Change in aligned ads</div><div class="big">' +
    (diff > 0 ? "+" : "") +
    diff +
    "</div><p>" +
    a.yes.length +
    " → " +
    b.yes.length +
    " of " +
    all.length +
    " · " +
    fmt(b.rate - a.rate) +
    " percentage points</p>" +
    bar(b) +
    '</div><div class="box"><h3>Baseline · ' +
    a.yes.length +
    " aligned</h3><p>" +
    summary(base) +
    "</p><small>" +
    a.no.length +
    " outside · " +
    a.unknown.length +
    " unknown</small><h3>Alternative · " +
    b.yes.length +
    " aligned</h3><p>" +
    summary(trial) +
    '</p><div class="chips">' +
    cite(gains, "Newly aligned") +
    cite(losses, "No longer aligned") +
    '</div><div class="chips">' +
    actions
      .map(
        ([name], i) =>
          '<button data-scenario="' + i + '">' + name + "</button>",
      )
      .join("") +
    "</div><small>Changes apply only to this session. Neither offer edits the report.</small></div>";
  $("#delta")
    .querySelectorAll("button[data-scenario]")
    .forEach(
      (b) =>
        (b.onclick = () => {
          actions[+b.dataset.scenario][1]();
          show();
        }),
    );
}

function skillButtons(list) {
  return list
    .map(
      (s) =>
        '<button type="button" data-focus="' +
        html(s) +
        '">' +
        html(s) +
        " · " +
        (Object.hasOwn(D.skills, s) ? D.skills[s] : 0) +
        "</button>",
    )
    .join("");
}
function graph(selected) {
  const focus = $("#focus").value,
    min = +$("#minimum").value;
  if (!focus) {
    $("#network").textContent = "No skill mentions in this sample.";
    return;
  }
  const edges = D.links
    .filter((x) => (x.a === focus || x.b === focus) && x.count >= min)
    .map((x) => ({ ...x, other: x.a === focus ? x.b : x.a }));
  const current = edges.find((x) => x.other === selected) || edges[0];
  const group = D.rows.filter((r) => r.skills.includes(focus));
  const points = edges.slice(0, 8).map((edge, i) => {
    const angle = (2 * Math.PI * i) / Math.min(8, edges.length) - Math.PI / 2;
    return {
      ...edge,
      x: 300 + 190 * Math.cos(angle),
      y: 235 + 174 * Math.sin(angle),
    };
  });
  const lines = points
    .map(
      (x) =>
        '<line x1="300" y1="235" x2="' +
        x.x +
        '" y2="' +
        x.y +
        '" stroke="' +
        (x.other === current.other ? "#0c8675" : "#abcfc6") +
        '" stroke-width="' +
        (2 + (7 * x.count) / group.length) +
        '"/>',
    )
    .join("");
  function node(x, y, s, count, active, center) {
    const label = s.length > 17 ? s.slice(0, 16) + "…" : s;
    return (
      '<g transform="translate(' +
      x +
      " " +
      y +
      ')" ' +
      (center
        ? ""
        : 'class="vertex" role="button" tabindex="0" data-node="' +
          html(s) +
          '"') +
      "><title>" +
      html(s) +
      '</title><rect x="-80" y="-23" width="160" height="46" rx="15" fill="' +
      (center ? "#103e38" : active ? "#a5efce" : "white") +
      '" stroke="#7bbdaf"/><g fill="' +
      (center ? "white" : "#123633") +
      '" text-anchor="middle"><text font-size="15" font-weight="650" y="-3">' +
      html(label) +
      '</text><text font-size="13" y="14">' +
      count +
      (center ? " ads" : " shared") +
      "</text></g></g>"
    );
  }
  $("#network").innerHTML =
    '<svg viewBox="0 0 600 470" role="group" aria-label="Skill neighbours"><circle cx="300" cy="235" r="177" stroke="#adcfc2" fill="none" stroke-dasharray="4 7"/>' +
    lines +
    points
      .map((x) =>
        node(x.x, x.y, x.other, x.count, x.other === current.other, false),
      )
      .join("") +
    node(300, 235, focus, group.length, false, true) +
    "</svg>";
  const ids = current
    ? group.filter((r) => r.skills.includes(current.other)).map((r) => r.id)
    : [];
  $("#pairs").innerHTML =
    '<div class="dark"><div class="eyebrow">Selected connection</div>' +
    (current
      ? "<h2>" +
        html(focus) +
        " + " +
        html(current.other) +
        "</h2><p>" +
        ids.length +
        " of " +
        group.length +
        " " +
        html(focus) +
        " ads also mention " +
        html(current.other) +
        ".</p><p>" +
        fmt(current.jaccard * 100) +
        "% Jaccard similarity · shared ads divided by ads with either skill.</p>" +
        cite(ids, "See shared ads") +
        '<div class="chips"><button data-focus="' +
        html(current.other) +
        '">Refocus here</button><button id="testPair">Test this pair →</button></div>'
      : "<h2>" +
        html(focus) +
        "</h2><p>No neighbours at this threshold.</p>" +
        cite(
          group.map((r) => r.id),
          "See mentions",
        )) +
    '</div><div class="box"><h3>All qualifying neighbours</h3>' +
    edges
      .map(
        (x) =>
          '<button class="stat" aria-pressed="' +
          (current.other === x.other) +
          '" data-node="' +
          html(x.other) +
          '"><span>' +
          html(x.other) +
          "</span><b>" +
          x.count +
          " shared</b></button>",
      )
      .join("") +
    "<small>Small counts can give high similarity. Review the cited ads.</small></div>";
  if ($("#testPair"))
    $("#testPair").onclick = () => {
      fit = {
        budget: null,
        skills: [focus, current.other],
        level: "",
        mode: "",
      };
      goto("fit");
    };
  document.querySelectorAll("[data-node]").forEach((el) => {
    el.onclick = () => graph(el.dataset.node);
    if (el.tagName.toLowerCase() === "g")
      el.onkeydown = (e) => {
        if (["Enter", " "].includes(e.key)) {
          e.preventDefault();
          el.onclick();
        }
      };
  });
}
document.addEventListener("click", (e) => {
  const f = e.target.closest("[data-focus]");
  if (!f) return;
  const k = f.dataset.focus;
  if (!Object.hasOwn(D.skills, k)) return;
  $("#focus").value = k;
  $("#minimum").value = "1";
  if (location.hash === "#graph") graph();
  else goto("graph");
});
function setScope(ids) {
  scope = ids;
  $("#scope").textContent = ids
    ? ids.length + " selected ads"
    : all.length + " ads · full report";
  $("#resetScope").hidden = !ids;
}
function initChat() {
  setScope(null);
  $("#resetScope").onclick = () => setScope(null);
  $("#clearChat").onclick = () => {
    $("#messages").replaceChildren();
    setScope(null);
  };
  const top = Object.keys(D.skills)[0];
  const examples = [
    "What is the median salary?",
    "Which employers are hiring?",
    ...(top ? ["How many ads mention " + top + "?"] : []),
    "What responsibilities are described?",
  ];
  $("#prompts").innerHTML = examples
    .map((x) => "<button>" + html(x) + "</button>")
    .join("");
  $("#prompts")
    .querySelectorAll("button")
    .forEach(
      (b) =>
        (b.onclick = () => {
          if (!waiting) {
            $("#question input").value = b.textContent;
            $("#question").requestSubmit();
          }
        }),
    );
}
$("#question").onsubmit = async (e) => {
  e.preventDefault();
  const input = $("#question input"),
    text = input.value.trim();
  if (!text || waiting) return;
  const block = document.createElement("article");
  const prefix = '<div class="bubble">' + html(text) + "</div>";
  block.innerHTML =
    prefix +
    '<p role="status">Checking saved evidence… Local retrieval can take a minute.</p>';
  $("#messages").append(block);
  $("#messages").scrollTop = $("#messages").scrollHeight;
  waiting = true;
  $("#question button").disabled = true;
  input.value = "";
  try {
    const result = await api("explore/" + D.id + "/ask", { text, scope });
    block.innerHTML =
      prefix +
      "<small>" +
      html(result.method) +
      " · " +
      result.base +
      " ads in scope" +
      (result.filters?.length ? " · " + html(result.filters.join(" · ")) : "") +
      "</small><p>" +
      html(result.text) +
      "</p>" +
      result.quotes
        .map(
          (q) =>
            "<blockquote>" +
            html(q.text) +
            "<br>" +
            cite([q.id], byId.get(q.id).company || "Source") +
            "</blockquote>",
        )
        .join("") +
      '<div class="row">' +
      cite(result.ids, "View evidence") +
      (result.ids.length
        ? '<button class="narrow">Ask about these →</button>'
        : "") +
      "</div>";
    const narrow = block.querySelector(".narrow");
    if (narrow)
      narrow.onclick = () => {
        setScope(result.ids);
        input.focus();
      };
  } catch (err) {
    block.innerHTML = prefix + "<p>" + html(err.message) + "</p>";
    input.value = text;
  } finally {
    waiting = false;
    $("#question button").disabled = false;
    $("#messages").scrollTop = $("#messages").scrollHeight;
  }
};
$("#jdForm textarea").oninput = (e) => {
  $("#wordcount").textContent =
    (e.target.value.trim().match(/\S+/g) || []).length + " words";
  $("#review").innerHTML =
    '<div class="box">Analyse the current text to refresh your review.</div>';
};
$("#jdForm").onsubmit = async (e) => {
  e.preventDefault();
  const text = $("#jdForm textarea").value.trim();
  if (!text) {
    $("#review").textContent = "Enter a job description.";
    return;
  }
  const submit = $("#jdForm button");
  submit.disabled = true;
  try {
    const result = await api("explore/" + D.id + "/review", { text });
    if ($("#jdForm textarea").value.trim() !== text) return;
    const known = result.found.filter((s) => Object.hasOwn(D.skills, s)),
      absent = result.found.filter((s) => !Object.hasOwn(D.skills, s));
    $("#review").innerHTML =
      '<section class="box"><div class="eyebrow">Draft review</div><h2>' +
      known.length +
      " of " +
      result.found.length +
      ' detected skills seen in this market sample</h2><div class="chips">' +
      skillButtons(known) +
      "</div>" +
      (absent.length
        ? "<p>Not observed · " + html(absent.join(", ")) + "</p>"
        : "") +
      cite(result.matches, "All skills together") +
      "<h3>Review before publishing</h3><ul>" +
      [...result.findings, ...result.edits]
        .map((f) => "<li>" + html(f) + "</li>")
        .join("") +
      "</ul>" +
      (result.findings.length + result.edits.length === 0
        ? "<p>No flags under the current rules.</p>"
        : "") +
      '<h3>Other frequently seen terms</h3><div class="chips">' +
      skillButtons(result.missing) +
      "</div><small>Explore the evidence before adding requirements. A term match does not establish that it is mandatory.</small>" +
      '<label>Edited draft<textarea rows="11" id="draft"></textarea></label><button id="downloadDraft" class="primary">Save draft ↓</button></section>';
    $("#draft").value = result.revised;
    $("#downloadDraft").onclick = () => {
      const url = URL.createObjectURL(
        new Blob([$("#draft").value], { type: "text/plain" }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download = "reviewed-job-description.txt";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    };
  } catch (err) {
    $("#review").textContent = err.message;
  } finally {
    submit.disabled = false;
  }
};
init().catch((e) => {
  $("#heading").textContent = "Choose a report";
  $("#error").hidden = false;
  $("#error").textContent = e.message;
});

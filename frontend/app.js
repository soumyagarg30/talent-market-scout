const $ = (s) => document.querySelector(s),
  view = $("#view"),
  dialog = $("dialog");
const esc = (v) =>
  String(v ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const title = (r) =>
  r.approved?.title_variants?.length
    ? esc(r.approved.title_variants[0]) + " · " + esc(r.approved.location)
    : esc(r.request.role) + " · " + esc(r.request.location);
const button =
  '<button class="link" data-settings>Connection settings</button>';
let timer,
  version = 0;
function fail(e) {
  $("#notice").textContent = e.message;
  $("#notice").hidden = false;
}
async function api(path, body) {
  const r = await fetch(
    "/api/" + path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const data = await r.json();
  if (!r.ok) throw Error(data.error);
  return data;
}
async function check() {
  const s = await api("status"),
    unavailable = s.retry_after
      ? "Ollama timed out. Check again in " +
        Number(s.retry_after) +
        " seconds."
      : "Start Ollama and install the configured model.",
    ready = !s.missing.length,
    budget = s.remaining + " of 25 local Adzuna calls remaining.";
  $("#connect i").className = ready && s.online ? "ok" : "";
  $("#details").innerHTML =
    "<h3>Ollama · " +
    esc(s.model) +
    "</h3><p>" +
    (s.online ? "Available locally. No API key needed." : unavailable) +
    "</p><h3>Adzuna · " +
    (ready ? "Credentials present" : "Setup required") +
    '</h3><p>Get an app ID and key from the <a href="https://developer.adzuna.com/" target="_blank" rel="noopener">Adzuna developer portal ↗</a>. Save them in the project’s <code>.env</code> file.</p><pre>ADZUNA_APP_ID=\nADZUNA_APP_KEY=</pre><p>' +
    (ready ? budget : "Missing " + s.missing.join(", ")) +
    "</p>";
  if ($("#model")) {
    $("#model").innerHTML =
      '<i class="' +
      (s.online ? "ok" : "") +
      '"></i>Ollama · ' +
      esc(s.model) +
      (s.online ? "" : " unavailable");
    $("#research button.primary").disabled = !s.online;
    $("#setup").innerHTML = ready
      ? budget
      : "Plan locally now. Connect Adzuna to fetch listings. " + button;
  }
  if ($("#launch")) {
    $("#launch").disabled = !ready || !s.online || !s.remaining;
    $("#gate").innerHTML = !ready
      ? "Add Adzuna credentials to start collecting jobs. " + button
      : !s.online
        ? unavailable + " " + button
        : budget + " A search can use multiple calls.";
  }
}
document.addEventListener("click", (e) => {
  if (e.target.closest("#connect,[data-settings]")) {
    dialog.showModal();
    check().catch(fail);
  }
});
$("#refresh").onclick = () => check().catch(fail);
function submit(form, path, convert) {
  form.onsubmit = async (e) => {
    e.preventDefault();
    const b = form.querySelector(".primary");
    b.disabled = true;
    try {
      const body = convert(new FormData(form));
      const { id } = await api(path, body);
      if (location.hash === "#run/" + id) render();
      else location.hash = "run/" + id;
    } catch (e) {
      b.disabled = false;
      fail(e);
    }
  };
}
function paused(r) {
  const p = r.pause.plan,
    path = "runs/" + r.id + "/resume";
  if (!p) {
    view.innerHTML +=
      '<form class="card" id="questions"><h2>Refine your request</h2>' +
      r.pause.questions
        .map(
          (q, i) =>
            "<label>" +
            esc(q) +
            '<input name="q' +
            i +
            '" maxlength="200"></label>',
        )
        .join("") +
      '<button class="primary">Continue →</button></form>';
    submit($("#questions"), path, (f) => Array.from(f.values()));
    return;
  }
  view.innerHTML +=
    '<form class="card" id="plan"><div class="row"><h2>Review search plan</h2><small>Step 2 of 3</small></div><label>Job titles · 2–4, separated by commas<input name="titles" required value="' +
    esc(p.title_variants.join(", ")) +
    '"></label><div class="grid"><label>Location<input required name="location" value="' +
    esc(p.location) +
    '"></label><label>Country<select required name="country_code">' +
    Object.entries({
      ...(p.country_code === "zz" ? { "": "Choose a supported country" } : {}),
      in: "India",
      us: "United States",
      gb: "United Kingdom",
      ca: "Canada",
      au: "Australia",
      fr: "France",
      de: "Germany",
    })
      .map(
        ([k, v]) =>
          '<option value="' +
          k +
          '" ' +
          (p.country_code === k ? "selected" : "") +
          ">" +
          v +
          "</option>",
      )
      .join("") +
    '</select></label><label>Listing age in days<input name="days" type="number" required min="1" max="90" value="' +
    p.max_days_old +
    '"></label><label>Target postings<input name="target" type="number" required min="1" max="500" value="' +
    p.target_n +
    '"></label></div><p>' +
    esc(p.assumption) +
    '</p><label class="check"><input type="checkbox" name="single" checked> Limit to one page per attempt</label><small>The model chooses the search terms. Low coverage can trigger two wider attempts. Each page uses at most two calls. A rate limit or 503 stops collection.</small><div class="actions"><small id="gate"></small><button id="launch" disabled class="primary">Search Adzuna →</button></div></form>';
  const target = $("#plan [name=target]"),
    single = $("#plan [name=single]");
  function size() {
    target.max = single.checked ? 50 : 500;
    target.value = Math.min(target.max, p.target_n);
  }
  single.onchange = size;
  size();
  submit($("#plan"), path, (f) => ({
    ...p,
    title_variants: f
      .get("titles")
      .split(",")
      .map((x) => x.trim())
      .filter(Boolean),
    location: f.get("location").trim(),
    country_code: f.get("country_code"),
    single_page: f.has("single"),
    target_n: f.has("single")
      ? Math.min(50, +f.get("target"))
      : +f.get("target"),
    max_days_old: +f.get("days"),
  }));
}
function exploreLinks(id) {
  const actions = [
    ["fit", "Feasibility", "Test your offer"],
    ["compare", "What if?", "Compare scenarios"],
    ["ask", "Ask Scout", "Check the evidence"],
    ["jd", "JD review", "Edit your listing"],
    ["graph", "Skill graph", "Trace connections"],
  ];
  return (
    '<div class="exploreLinks">' +
    actions
      .map(
        ([k, name, detail]) =>
          '<a href="/explore.html?run=' +
          id +
          "#" +
          k +
          '"><strong>' +
          name +
          " ↗</strong><small>" +
          detail +
          "</small></a>",
      )
      .join("") +
    "</div>"
  );
}
function report(r) {
  const b = r.brief,
    s = r.stats,
    rec = b.recommendations,
    o = b.outlook;
  const links = ["brief.md", "brief.json", "evidence.json"]
    .map(
      (n) =>
        '<a class="btn" href="/api/runs/' +
        r.id +
        "/" +
        n +
        '">↓ ' +
        n +
        "</a>",
    )
    .join("");
  const list = r.sources
    .map(
      (x) =>
        "<article>" +
        (/^https?:\/\//i.test(x.url)
          ? '<a target="_blank" rel="noopener noreferrer" href="' +
            esc(x.url) +
            '">' +
            esc(x.title) +
            " ↗</a>"
          : esc(x.title)) +
        "<br><small>" +
        esc(x.company) +
        " · " +
        esc(x.location) +
        "</small></article>",
    )
    .join("");
  const skills = Object.entries(s.skills)
    .map(
      ([k, v]) =>
        '<div class="row"><b>' +
        esc(k) +
        "</b><small>" +
        v +
        " of " +
        s.n +
        '</small></div><meter value="' +
        v +
        '" max="' +
        s.n +
        '"></meter>',
    )
    .join("");
  view.innerHTML +=
    exploreLinks(r.id) +
    '<section class="card"><div class="eyebrow">Market brief · Step 3 of 3</div><p>' +
    esc(b.summary) +
    '</p><div class="grid three">' +
    [
      ["Relevant postings", s.n],
      ["Employers", s.employers],
      ["Pay disclosed", Math.round(s.pay.disclosure_share * 100) + "%"],
    ]
      .map(
        ([k, v]) =>
          "<div><small>" +
          k +
          '</small><strong class="metric">' +
          v +
          "</strong></div>",
      )
      .join("") +
    "</div>" +
    outlookPanel(s, o) +
    b.insights
      .map(
        (i) =>
          '<article><div class="row"><b>' +
          esc(i.topic) +
          '</b><span class="tag ' +
          i.confidence +
          '">' +
          i.confidence +
          " · n = " +
          i.postings_count +
          "</span></div><p>" +
          esc(i.statement) +
          "</p></article>",
      )
      .join("") +
    '<div class="grid"><div><h3>Skills by posting</h3>' +
    (skills || "No skills verified") +
    "</div><div><h3>Hiring recommendations</h3>" +
    esc(rec.title) +
    "<p>" +
    esc(rec.salary_band) +
    "</p>" +
    esc(rec.skills.join(" · ")) +
    "</div></div><details><summary>Source listings (" +
    r.sources.length +
    ")</summary>" +
    list +
    '</details><div class="actions">' +
    links +
    "</div></section>";
}
async function render() {
  const current = ++version;
  clearTimeout(timer);
  $("#notice").hidden = true;
  const hash = location.hash.slice(1);
  $("#history").className = hash === "history" ? "active" : "";
  $("#new").className = hash === "history" ? "" : "active";
  try {
    if (hash === "history") {
      const runs = await api("runs");
      if (current !== version) return;
      view.innerHTML =
        '<div class="eyebrow">Local workspace</div><h1>Research history</h1><p>Reopen reports and continue pending searches across sessions.</p><label>Filter searches<input id="filter" type="search" placeholder="Role, city or status"></label><section class="card" id="saved"></section>';
      const filter = $("#filter");
      filter.oninput = () => {
        $("#saved").innerHTML = cards(
          runs.filter((r) =>
            [r.request.role, r.request.location, title(r), r.phase, r.rating]
              .join(" ")
              .toLowerCase()
              .includes(filter.value.toLowerCase()),
          ),
        );
      };
      filter.oninput();
    } else if (/^run\/[a-f0-9]{32}$/.test(hash)) {
      const r = await api("runs/" + hash.slice(4));
      if (current !== version) return;
      view.innerHTML =
        '<div class="eyebrow">Research workspace</div><h1>' +
        title(r) +
        "</h1>";
      if (r.phase === "paused") paused(r);
      else if (r.phase === "done") {
        if (r.warning)
          view.innerHTML +=
            '<div class="warn">Partial results · ' + esc(r.warning) + "</div>";
        report(r);
      } else if (r.error)
        view.innerHTML +=
          '<div class="warn">' +
          esc(r.error) +
          "</div>" +
          (r.phase === "empty"
            ? '<div class="chips"><a href="/api/runs/' +
              r.id +
              '/brief.json">Download diagnostics</a> · <a href="/api/runs/' +
              r.id +
              '/brief.md">Download notes</a></div>'
            : "") +
          '<a href="#new">New search →</a>';
      else {
        const queued = r.phase === "queued";
        const duration = (n) =>
          Math.floor(n / 60) + "m " + String(n % 60).padStart(2, "0") + "s";
        const total = Math.max(r.collected || 0, r.found || 0);
        const analysing = total > r.processed && r.found === total;
        const estimate = analysing
          ? r.eta > 0
            ? "About " + duration(r.eta) + " left for this analysis round"
            : r.processed
              ? "Updating estimate…"
              : "Estimating after the first batch…"
          : "";
        view.innerHTML += `<section class="card" role="status">
          <div class="row"><span class="eyebrow">${queued ? "Queued" : r.attempt ? "Search attempt " + Number(r.attempt) : "Preparing"}</span><strong>${duration(r.elapsed || 0)} elapsed</strong></div>
          <h2>${queued ? "Waiting for the previous run" : esc(r.operation || "Starting research")}</h2>
          <progress aria-label="Listing analysis" ${analysing ? 'max="' + total + '" value="' + Number(r.processed) + '"' : ""}></progress>
          <p>${total} collected · ${Number(r.processed)} analysed · ${Number(r.remaining)} Adzuna calls left</p>
          ${r.warning ? '<div class="warn">' + esc(r.warning) + "</div>" : ""}
          <small>${estimate} You can return from History.</small></section>`;
        timer = setTimeout(render, 2000);
        return;
      }
      if (r.notes.length)
        view.insertAdjacentHTML(
          "beforeend",
          '<details class="card"><summary>Run notes</summary><pre>' +
            esc(r.notes.join("\n\n")) +
            "</pre></details>",
        );
    } else {
      view.replaceChildren($("#home").content.cloneNode(true));
      const [prefs, runs] = await Promise.all([
        api("preferences"),
        api("runs"),
      ]);
      if (current !== version) return;
      const form = $("#research"),
        memory = $("#memory");
      let applied = Boolean(prefs.location);
      if (applied) {
        for (const k of ["location", "work_mode", "currency", "seniority"])
          form.elements[k].value = prefs[k] || "";
        memory.hidden = false;
        memory.innerHTML =
          "<span>Saved preferences applied · " +
          esc(prefs.country.toUpperCase()) +
          '</span><button type="button" class="link">Forget preferences</button>';
        memory.querySelector("button").onclick = async () => {
          try {
            await api("preferences", {});
            applied = false;
            memory.hidden = true;
            for (const k of ["location", "work_mode", "currency", "seniority"])
              if (form.elements[k].value === prefs[k])
                form.elements[k].value = "";
          } catch (e) {
            fail(e);
          }
        };
      }
      if (runs.length)
        $("#recent").innerHTML =
          '<div class="row"><h2>Recent research</h2><a href="#history">View history →</a></div>' +
          cards(runs.slice(0, 3));
      const latest = runs.find((r) => r.phase === "done");
      if (latest)
        $("#recent").insertAdjacentHTML(
          "afterbegin",
          '<div class="miniTitle">Explore · ' +
            title({ ...latest, approved: latest.target }) +
            "</div>" +
            exploreLinks(latest.id),
        );
      submit(form, "runs", (f) => ({
        ...Object.fromEntries(f),
        remember: f.has("remember"),
        apply_memory: applied,
      }));
    }
    await check();
  } catch (e) {
    fail(e);
  }
}
window.onhashchange = render;
render();

function cards(runs) {
  return (
    runs
      .map(
        (r) =>
          '<a class="researchRow" href="#run/' +
          r.id +
          '"><div><b>' +
          title({ ...r, approved: r.target }) +
          "</b><small>" +
          new Date(r.created).toLocaleDateString(undefined, {
            day: "numeric",
            month: "short",
            year: "numeric",
          }) +
          (r.sample ? " · Live sample" : "") +
          (r.count ? " · " + r.count + " relevant listings" : "") +
          '</small></div><span class="tag">' +
          esc(r.rating || r.phase) +
          " →</span></a>",
      )
      .join("") || "<p>No matching research.</p>"
  );
}
function outlookPanel(s, o) {
  const t = s.signals;
  const bars = (obj, total) =>
    Object.entries(obj)
      .map(
        ([name, count]) =>
          '<div class="bar"><span>' +
          esc(name) +
          "</span><b>" +
          count +
          '</b><div><i style="width:' +
          Math.round((count / total) * 100) +
          '%"></i></div></div>',
      )
      .join("");
  const pct = (count, total) =>
    total ? Math.round((count / total) * 100) + "%" : "—";
  const metrics = [
    ["Posted in 7 days", t.recent, t.dated],
    ["Distinct employers per named ad", t.employers, t.named],
    ["Top three employers’ share", t.top_three, t.named],
  ];
  const money = (x) =>
    new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: s.currency,
      maximumFractionDigits: 0,
    }).format(x);
  return (
    '<section class="outlook"><div class="row"><div><div class="eyebrow">Hiring outlook</div><h2>' +
    esc(o.rating) +
    '</h2></div><span class="tag ' +
    o.confidence +
    '">' +
    esc(o.confidence) +
    " confidence</span></div><p>" +
    esc(o.reason) +
    '</p><div class="grid three">' +
    metrics
      .map(
        ([k, n, d]) =>
          "<div><small>" +
          k +
          '</small><strong class="metric">' +
          pct(n, d) +
          "</strong><small>" +
          n +
          " / " +
          d +
          "</small></div>",
      )
      .join("") +
    "</div><details><summary>How the rating works</summary><p>At least 10 relevant listings and 60% coverage for both dates and employers are required for an evidence-based rating. Smaller or incomplete samples use Competitive as a low-confidence assumption. Zero matches receive no rating. Hard to fill means at least 40% recent, at least 50 distinct employers per 100 named ads and at most 50% from the top three. Favourable means under 20% recent and at least 60% from the top three. Other qualifying samples are Competitive. These are rules of thumb for this sample.</p></details></section>" +
    '<div class="grid"><div><h3>Leading employers</h3>' +
    (bars(s.companies, s.n) || "Unavailable") +
    "</div><div><h3>Where listings are based</h3>" +
    bars(s.locations, s.n) +
    '</div></div><section class="pay"><h3>Disclosed annual pay</h3>' +
    (s.pay.n >= 3
      ? '<div class="grid three">' +
        [
          ["25th percentile", s.pay.p25],
          ["Median", s.pay.median],
          ["75th percentile", s.pay.p75],
        ]
          .map(
            ([k, v]) =>
              "<div><small>" +
              k +
              '</small><strong class="metric">' +
              money(v) +
              "</strong></div>",
          )
          .join("") +
        "</div>"
      : "<p>Too few disclosed salaries to recommend a range.</p>") +
    "<small>" +
    s.pay.n +
    " usable salaries after excluding estimates and outliers · " +
    esc(s.currency) +
    "</small></section>"
  );
}

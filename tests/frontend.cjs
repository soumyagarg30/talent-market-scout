// Run with jsdom installed. No network or model calls.
const { JSDOM } = require("jsdom"),
  fs = require("node:fs"),
  assert = require("node:assert/strict");
const dom = new JSDOM(fs.readFileSync("frontend/index.html", "utf8"), {
  url: "http://localhost/",
  runScripts: "outside-only",
});
const w = dom.window;
const select = (s) => w.document.querySelector(s);
const reports = JSON.parse(fs.readFileSync(0, "utf8"));
assert.ok(reports.length >= 2);
const responses = {
  status: { model: "local", online: true, remaining: 22, missing: [] },
  runs: reports,
  preferences: { location: "Austin", country: "us", currency: "USD" },
};
for (const r of reports) responses["runs/" + r.id] = r;
w.fetch = async (path) => ({
  ok: true,
  json: async () => responses[path.slice(5)],
});
w.eval(fs.readFileSync("frontend/app.js", "utf8"));
async function test() {
  await w.render();
  assert.equal(select("[name=location]").value, "Austin");
  assert.equal(select("#research button.primary").disabled, false);
  assert.ok(select(".researchRow"));
  w.location.hash = "#history";
  await w.render();
  assert.equal(
    w.document.querySelectorAll(".researchRow").length,
    reports.length,
  );
  select("#filter").value = "Bangalore";
  select("#filter").oninput();
  assert.ok(select(".researchRow"));
  for (const r of reports) {
    w.location.hash = "#run/" + r.id;
    await w.render();
    assert.equal(select(".outlook h2").textContent, r.stats.rating);
    assert.equal(
      w.document.querySelectorAll("details article").length,
      r.stats.n,
    );
    assert.equal(w.document.querySelectorAll(".btn").length, 3);
    assert.equal(select("#notice").hidden, true);
  }
  const r = reports[0];
  Object.assign(r, {
    phase: "running",
    operation: "Analysing listings with Ollama",
    elapsed: 77,
    attempt: 1,
    eta: 36,
    found: 16,
    processed: 4,
    remaining: 17,
    warning: "<b>Temporary error</b>",
  });
  w.location.hash = "#run/" + r.id;
  await w.render();
  assert.equal(select("progress").value, 4);
  assert.equal(select("progress").max, 16);
  assert.match(select('[role="status"]').textContent, /1m 17s elapsed/);
  assert.match(select('[role="status"]').textContent, /0m 36s left/);
  assert.equal(select(".warn b"), null);
  r.phase = "paused";
  r.pause = {
    plan: {
      title_variants: ["Data Analyst", "Senior Analyst"],
      location: "Bangalore",
      country_code: "in",
      max_days_old: 30,
      target_n: 150,
    },
  };
  w.location.hash = "#run/" + r.id;
  await w.render();
  assert.equal(select("#plan [name=target]").value, "50");
  assert.equal(select("#launch").disabled, false);
  select("#plan [name=single]").click();
  assert.equal(select("#plan [name=target]").value, "150");
  console.log(
    "Memory, history, filters, reports, sources and plan editor passed",
  );
  w.close();
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
  w.close();
});

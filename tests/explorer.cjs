const { JSDOM } = require("jsdom"),
  fs = require("node:fs"),
  assert = require("node:assert/strict");
const read = (p) => fs.readFileSync(p, "utf8");
const data = ["bangalore", "austin"].map((city) =>
  JSON.parse(read("samples/" + city + "/explorer.json")),
);
const wait = () => new Promise((r) => setTimeout(r, 20));
async function test(d) {
  const w = new JSDOM(read("frontend/explore.html"), {
    url: "http://localhost/explore.html?run=" + d.id,
    runScripts: "outside-only",
  }).window;
  const $ = (sel) => w.document.querySelector(sel);
  w.HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  w.HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  const calls = [];
  w.fetch = async (url, opt) => {
    calls.push([url, opt]);
    let response =
      url === "/api/explore"
        ? data.map((x) => ({
            id: x.id,
            created: x.created,
            request: { role: x.title, location: x.location },
          }))
        : d;
    if (url.endsWith("/ask"))
      response = {
        text: "<script>test</script>",
        method: "Count",
        ids: d.rows.slice(0, 2).map((r) => r.id),
        quotes: [],
        base: d.rows.length,
      };
    if (url.endsWith("/review"))
      response = {
        found: ["SQL"],
        missing: [],
        matches: [],
        findings: ["Missing pay"],
        edits: [],
        revised: "Edited draft",
      };
    return { ok: true, json: async () => response };
  };
  w.eval(read("frontend/compare.js"));
  w.eval(read("frontend/explore.js"));
  await wait();
  assert.equal($("#heading").textContent, d.title);
  assert.equal(
    $("#score .legend div:last-child b").textContent,
    String(d.rows.length - d.pay.n),
  );
  const budget = $("#controls input[type=number]");
  budget.value = "0";
  budget.oninput();
  assert.equal($("#score .big").textContent, "0%");
  $("#controls .clear").click();
  assert.equal($("#score .big").textContent, "All ads");
  $("#controls [data-skill]").click();
  $("#pin").click();
  await wait();
  assert.equal($("#delta .big").textContent, "0");
  const remove = [...w.document.querySelectorAll("[data-scenario]")].find((b) =>
    b.textContent.startsWith("Remove"),
  );
  remove.click();
  assert.ok(Number($("#delta .big").textContent) > 0);
  $("[data-tab=graph]").click();
  await wait();
  assert.ok($("#network svg .vertex"));
  $("#pairs [data-cite]").click();
  assert.equal(
    w.document.querySelectorAll("#evidence article").length,
    d.links[0].count,
  );
  $("#drawer button").click();
  $("#testPair").click();
  await wait();
  assert.equal(+$("#score .legend b").textContent, d.links[0].count);
  $("[data-tab=ask]").click();
  await wait();
  $("#question input").value = "How many jobs?";
  $("#question").requestSubmit();
  await wait();
  assert.ok(!$("#messages script"));
  $("#messages .narrow").click();
  $("#prompts button").click();
  await wait();
  assert.equal(JSON.parse(calls.at(-1)[1].body).scope.length, 2);
  $("#resetScope").click();
  $("[data-tab=jd]").click();
  await wait();
  $("#jdForm textarea").value = "SQL";
  $("#jdForm").requestSubmit();
  await wait();
  assert.equal($("#draft").value, "Edited draft");
  assert.ok(calls.every((x) => x[0].startsWith("/api/explore")));
  const m = w.measure(
    [
      { id: "a", pay: 20, skills: ["SQL"] },
      { id: "b", pay: null, skills: [] },
      { id: "c", pay: 21, skills: [] },
    ],
    { budget: 20, skills: ["SQL"] },
  );
  assert.equal(m.yes[0], "a");
  assert.equal(m.no[0], "c");
  assert.equal(m.unknown[0], "b");
  w.close();
  console.log(d.title, "five explorer flows passed");
}
(async () => {
  for (const d of data) await test(d);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});

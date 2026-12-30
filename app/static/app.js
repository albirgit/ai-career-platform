const $ = (s) => document.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const newId = () => ([1e7]+-1e3+-4e3+-8e3+-1e11).replace(/[018]/g, (c) => (c ^ crypto.getRandomValues(new Uint8Array(1))[0] & 15 >> c / 4).toString(16));
let data = null, session = newId(), applied = new Set(), city = "", jobLimit = 0;
const JOBS_PER_PAGE = 10;

const label = (s) => data?.labels?.[s] ?? s;
const chips = (list, kind) => list.length ? list.map((s) => `<span class="chip ${kind}">${esc(label(s))}</span>`).join("") : '<span class="muted">None</span>';
const stat = (label, value) => `<div class="card stat"><div class="label">${label}</div><b>${esc(value)}</b></div>`;
const sampleNote = () => data.is_sample ? '<p class="notice">These are made-up sample jobs for testing, not real vacancies.</p>' : "";

function notice(text) { const n = $("#notice"); n.textContent = text; n.hidden = !text; }

function jobCard(j) {
  const pct = Math.round(j.score * 100);
  const colour = pct >= 70 ? "#1f4d3f" : pct >= 40 ? "#a8833f" : "#b4603c";
  const meta = [j.company, j.location || j.city, j.is_remote && !/remote/i.test(j.location || j.city || "") ? "Remote" : "", j.date_posted ? "Posted " + String(j.date_posted).slice(0, 10) : "", j.source ? "Source: " + j.source : ""].filter(Boolean).join(" · ");
  const url = /^https?:\/\//.test(j.apply_url || "") ? j.apply_url : "";
  const action = !url ? '<span class="muted">This job has no link.</span>'
    : `<a class="btn" href="${esc(url)}" target="_blank" rel="noopener" data-apply="${esc(j.job_id)}">${applied.has(j.job_id) ? "Applied · open again ↗" : "Apply ↗"}</a>`;
  return `<article class="card job lift">
    <div class="head"><div class="ring" style="--p:${pct};--c:${colour}"><i>${pct}%</i></div>
      <div><h3>${esc(j.title)}</h3><div class="muted">${esc(meta)}</div></div></div>
    <div class="grid two"><div><div class="label">Skills you have</div>${chips(j.matched, "ok")}</div>
      <div><div class="label">Skills to learn</div>${chips(j.missing, "no")}</div></div>
    ${warnings(j)}
    <details><summary>Description and match explanation</summary><p>${esc(j.description || "No description given.")}</p><p class="muted">${esc(j.reason)}</p></details>
    <div class="actions">${action}<button class="btn ghost" disabled>Rewrite my CV (paid)</button></div></article>`;
}

function warnings(j) {
  const have = data.profile.experience_years || 0, out = [];
  if (j.required_missing?.length) out.push(`Required skills missing: ${j.required_missing.map(label).join(", ")}`);
  if (j.min_years > have) out.push(`Asks for ${j.min_years}+ years of experience, your CV shows ${have}`);
  return out.map((t) => `<p class="notice">${esc(t)}</p>`).join("");
}

function renderJobs() {
  const jobs = data.jobs, cities = [...new Set(jobs.map((j) => j.city).filter(Boolean))].sort();
  $("#jobs").innerHTML = `<h2>Your job matches</h2>${sampleNote()}
    <div class="grid three">${stat(`Matched jobs (${data.match_percent}%+)`, data.matched_total)}${stat("Best match", jobs.length ? Math.round(jobs[0].score * 100) + "%" : "-")}${stat("Strong matches (70%+)", jobs.filter((j) => j.score >= .7).length)}</div>
    <p class="center"><select id="city"><option value="">All cities</option>${cities.map((c) => `<option ${c === city ? "selected" : ""}>${esc(c)}</option>`).join("")}</select></p>
    <div id="job-list"></div>
    <p id="job-count" class="center muted"></p>
    <p class="center"><button id="more-jobs" class="btn ghost">Show more</button></p>`;
  jobLimit = 0;
  showMoreJobs();
}

// Adds the next jobs below the ones already on the page.
function showMoreJobs() {
  const found = data.jobs.filter((j) => !city || j.city === city);
  const next = found.slice(jobLimit, jobLimit + JOBS_PER_PAGE);
  jobLimit += JOBS_PER_PAGE;
  $("#job-list").insertAdjacentHTML("beforeend", next.map(jobCard).join("") || '<p class="notice">No jobs to show.</p>');
  $("#job-count").textContent = found.length ? `Showing ${Math.min(jobLimit, found.length)} of ${found.length} jobs` : "";
  $("#more-jobs").hidden = found.length <= jobLimit;
}

function renderSkills() {
  const wanted = {}, top = data.jobs.slice(0, data.top_jobs);
  top.forEach((j) => j.missing.forEach((s) => (wanted[s] ||= []).push(j.title)));
  const list = Object.entries(wanted).sort((a, b) => b[1].length - a[1].length);
  $("#skills").innerHTML = `<h2>Your skill-gap plan</h2>${sampleNote()}` + (!list.length ? '<p class="notice">No missing skills in your top jobs.</p>' :
    `<div class="card">${list.slice(0, 6).map(([s, t]) => `<div class="row"><b>${esc(label(s))}</b><span class="muted">${t.length} of your top ${top.length} jobs</span></div><div class="track"><i style="width:${t.length / top.length * 100}%"></i></div>`).join("")}</div>
    <h2>Courses</h2><div class="grid two">${list.map(([s, t]) => `<div class="card lift"><h3>${esc(label(s))}</h3><p class="muted">Needed for: ${esc(t.join(", "))}</p><ul>${(data.courses[s] || []).map((c) => `<li><a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.title)}</a> · ${esc(c.platform)}</li>`).join("") || "<li>No course listed yet.</li>"}</ul></div>`).join("")}</div>`);
}

function renderProfile() {
  const p = data.profile;
  const items = (list) => (list || []).map((x) => `<p>${esc(typeof x === "string" ? x : Object.values(x).join(", "))}</p>`).join("") || '<p class="muted">Nothing found in the CV.</p>';
  $("#profile").innerHTML = `<h2>${esc(p.name || "Your profile")}</h2><p class="muted">${esc(p.email)}</p>
    <div class="grid three">${stat("Skills found", p.skills.length)}${stat("Experience", (p.experience_years || 0) + " years")}${stat("Projects found", (p.projects || []).length)}</div>
    <h2>Skills</h2><div class="card">${chips(p.skills, "ok")}</div>
    <div class="grid two"><div><h2>Education</h2><div class="card">${items(p.education)}</div></div><div><h2>Projects</h2><div class="card">${items(p.projects)}</div></div></div>`;
}

function route() {
  const page = ["jobs", "skills", "courses", "profile"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "home";
  document.querySelectorAll("section").forEach((s) => s.classList.toggle("on", s.id === page));
  document.querySelectorAll(".tabs a").forEach((a) => a.classList.toggle("on", a.hash === "#" + page));
  if (page !== "home" && page !== "courses" && !data) { location.hash = "home"; notice("Upload your CV first."); }
  scrollTo(0, 0);
}

async function load(request) {
  notice("Matching your jobs...");
  try {
    const res = await request();
    const body = await res.json();
    if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Something went wrong.");
    data = body; city = "";
    renderJobs(); renderSkills(); renderProfile(); notice("");
    location.hash = "jobs";
  } catch (e) { notice(e.message || "Could not reach the server."); }
}

function upload(file) {
  if (!file) return;
  const form = new FormData(); form.append("cv", file);
  load(() => fetch("/api/match", { method: "POST", body: form }));
}

$("#file").onchange = (e) => { upload(e.target.files[0]); e.target.value = ""; };
$("#sample").onclick = () => load(() => fetch("/api/sample"));
const drop = $("#drop");
drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); upload(e.dataTransfer.files[0]); };

$("#jobs").onclick = (e) => {
  if (e.target.id === "more-jobs") return showMoreJobs();
  const id = e.target.dataset.apply;
  if (!id) return;
  if (applied.has(id)) return;
  applied.add(id); e.target.textContent = "Applied · open again ↗";
  fetch("/api/apply", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ session_id: session, job_id: id }) }).catch(() => {});
};
$("#jobs").onchange = (e) => { if (e.target.id === "city") { city = e.target.value; renderJobs(); } };

$("#delete").onclick = async () => {
  const res = await fetch("/api/data/" + session, { method: "DELETE" }).catch(() => null);
  data = null; applied = new Set();
  ["#jobs", "#skills", "#profile"].forEach((s) => ($(s).innerHTML = ""));
  if (res?.ok) session = newId();
  location.hash = "home";
  notice(res?.ok ? "Your data was deleted." : "Screen cleared, but saved applications could not be deleted.");
};
addEventListener("hashchange", route);
route();

// Course library (works without a CV)
let library = [], limit = 30;
function renderLibrary() {
  const words = $("#search").value.toLowerCase().trim(), topic = $("#topic").value;
  const found = library.filter((c) => (!topic || c.topic === topic) && (c.title + " " + c.topic + " " + c.platform).toLowerCase().includes(words));
  $("#total").textContent = `${found.length} free courses`;
  $("#list").innerHTML = found.slice(0, limit).map((c) => `<a class="card lift" href="${esc(c.url)}" target="_blank" rel="noopener"><div class="label">${esc(c.topic)}</div><b>${esc(c.title)}</b><p class="muted">${esc(c.platform)}</p></a>`).join("") || '<p class="muted">No courses found.</p>';
  $("#more").hidden = found.length <= limit;
}
fetch("/api/courses").then((r) => r.json()).then((all) => {
  const seen = new Set();
  Object.entries(all).forEach(([topic, list]) => list.forEach((c) => { if (!seen.has(c.url)) { seen.add(c.url); library.push({ ...c, topic }); } }));
  $("#topic").innerHTML = '<option value="">All topics</option>' + Object.keys(all).sort().map((t) => `<option>${esc(t)}</option>`).join("");
  renderLibrary();
});
$("#search").oninput = () => { limit = 30; renderLibrary(); };
$("#topic").onchange = () => { limit = 30; renderLibrary(); };
$("#more").onclick = () => { limit += 30; renderLibrary(); };

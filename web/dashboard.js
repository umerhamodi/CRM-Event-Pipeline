"use strict";
const $ = (id) => document.getElementById(id);
const nf = new Intl.NumberFormat("en-US");
const usd = new Intl.NumberFormat("en-US", {style:"currency",currency:"USD",maximumFractionDigits:2});
const percent = new Intl.NumberFormat("en-US", {style:"percent",maximumFractionDigits:1});
const stages = ["lead","qualified","proposal","won","lost"];
const title = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const el = (tag, cls, value) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (value !== undefined) node.textContent = value;
  return node;
};
let busy = false;
function render(data) {
  const m = data.metrics;
  $("pipeline").textContent = usd.format(m.open_pipeline_cents/100);
  $("win-rate").textContent = m.closed_win_rate == null ? "—" : percent.format(m.closed_win_rate);
  $("events").textContent = nf.format(m.events);
  $("quarantine").textContent = nf.format(m.quarantined_distinct);
  const max = Math.max(1, ...stages.map((key)=>m.funnel_deals_ever_at_stage[key]));
  $("funnel").replaceChildren(...stages.map((stage) => {
    const row = el("li", "bar-row");
    const count = m.funnel_deals_ever_at_stage[stage];
    const track = el("div","track");
    const meter = el("div","meter " + stage);
    meter.style.width = (100*count/max) + "%";
    track.append(meter);
    row.append(el("span","bar-label",title(stage)),track,el("strong","bar-value",nf.format(count)));
    return row;
  }));
  const run = data.runs[0];
  $("run-name").textContent = run?.name ?? "No runs yet";
  $("last-run").replaceChildren(...(run ? [["inserted","Inserted"],["duplicate","Duplicates"],["late","Late"],["rejected","Rejected"]].map(([k,v]) => {
    const card = el("div","run-metric");
    card.append(el("strong", "", nf.format(run[k])),el("span","",v)); return card;
  }) : [el("p","empty","Load sample batches to start.")]));
  const reject = $("rejects");
  reject.replaceChildren(el("strong","","Quarantine reasons"));
  if (!data.reasons.length) reject.append(el("p","empty","No invalid rows."));
  for (const row of data.reasons) {
    const detail = el("div","reason");
    detail.append(el("span","",row.reason),el("b","",row.count)); reject.append(detail);
  }
  const rows = data.deals.map((deal) => {
    const row = el("tr");
    const cell = el("td"); cell.append(el("span","stage "+deal.stage,title(deal.stage)));
    row.append(el("td","id",deal.deal_id),el("td","",deal.event_time.slice(0,16).replace("T"," ")),cell,el("td","amount",usd.format(deal.amount_cents/100)));
    return row;
  });
  if (!rows.length) { const row=el("tr"); const cell=el("td","empty","No deals match this view.");cell.colSpan=4;row.append(cell);rows.push(row); }
  $("deals").replaceChildren(...rows);
  $("export").href="/api/export?stage="+encodeURIComponent($("stage").value);
}
async function request(url, options) {
  const response = await fetch(url,options);
  const data = await response.json();
  if(!response.ok) throw new Error(data.error || "Request failed.");
  return data;
}
async function refresh(action) {
  if(busy) return;
  busy = true;
  const controls = document.querySelectorAll("button[data-action], #stage");
  controls.forEach((button)=>button.disabled=true);
  try {
    let data;
    if(action) {
      data = await request("/api/batches",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action})});
      if($("stage").value !== "all") data = await request("/api/dashboard?stage="+encodeURIComponent($("stage").value));
    } else data = await request("/api/dashboard?stage="+encodeURIComponent($("stage").value));
    render(data);
    const run=data.runs[0];
    $("status").className="status";
    $("status").textContent = action === "reset" ? "Workspace reset. Load a batch to begin." :
      action && run ? run.name+": "+run.inserted+" inserted · "+run.duplicate+" duplicates · "+run.rejected+" rejected." :
      "Demo workspace ready · metrics calculated from SQLite";
  } catch (error) {
    $("status").className="status error";
    $("status").textContent="Unable to update the workspace: "+error.message;
  } finally {
    controls.forEach((button)=>button.disabled=false);
    busy=false;
  }
}
document.querySelectorAll("button[data-action]").forEach((button)=>button.addEventListener("click",()=>refresh(button.dataset.action)));
$("stage").addEventListener("change",()=>refresh());
refresh();

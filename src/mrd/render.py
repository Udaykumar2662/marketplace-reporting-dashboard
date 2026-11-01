"""HTML rendering.

One self-contained file. No CDN, no build step, no network at load time --
because a reporting pack gets emailed, dropped on a shared drive and opened
on a locked-down laptop, and anything that reaches out for a script is a page
that renders blank at exactly the wrong moment.

Every view on the page is computed from one embedded array of
``{date, channel, units, value}`` rows. Filtering recomputes the KPI row, the
chart and both grids from that same array, so a filtered view cannot drift
from an unfiltered one -- the rule in ``tieout.py``, enforced by construction
rather than by checking afterwards.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

import pandas as pd

CSS = """
*,*::before,*::after{box-sizing:border-box}
:root{
  --bg:#f4f6f7;--card:#fff;--line:#dde3e6;--fg:#15202b;--muted:#5d6b76;
  --accent:#0f6e7a;--ok:#1b7a4b;--bad:#b4342a;--warn:#9a6b10;--chip:#eef2f4;
}
@media (prefers-color-scheme:dark){:root{
  --bg:#0d1417;--card:#141d21;--line:#243137;--fg:#e6edf0;--muted:#92a3ac;
  --accent:#4ecdc4;--ok:#4ec98a;--bad:#e8705f;--warn:#d9a441;--chip:#1b262b;
}}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 -apple-system,
  BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:28px 18px 60px}
h1{font-size:21px;margin:0 0 2px;letter-spacing:-.01em}
.sub{color:var(--muted);font-size:13px;margin:0 0 20px}
.banner{padding:10px 14px;border-radius:6px;font-size:13px;margin:0 0 20px;
  border:1px solid transparent}
.banner.ok{background:color-mix(in srgb,var(--ok) 12%,transparent);
  border-color:color-mix(in srgb,var(--ok) 35%,transparent);color:var(--ok)}
.banner.bad{background:color-mix(in srgb,var(--bad) 12%,transparent);
  border-color:color-mix(in srgb,var(--bad) 40%,transparent);color:var(--bad)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
  gap:1px;background:var(--line);border:1px solid var(--line);border-radius:6px;
  overflow:hidden;margin-bottom:22px}
.kpi{background:var(--card);padding:14px 16px}
.kpi b{display:block;font-size:22px;letter-spacing:-.02em;
  font-variant-numeric:tabular-nums}
.kpi span{display:block;font-size:11px;text-transform:uppercase;
  letter-spacing:.07em;color:var(--muted);margin-top:4px}
.filters{display:flex;flex-wrap:wrap;gap:7px;margin-bottom:18px;align-items:center}
.filters .lbl{font-size:11px;text-transform:uppercase;letter-spacing:.07em;
  color:var(--muted);margin-right:4px}
.chip{border:1px solid var(--line);background:var(--chip);color:var(--muted);
  border-radius:999px;padding:5px 12px;font-size:12.5px;cursor:pointer}
.chip[aria-pressed="true"]{background:var(--accent);border-color:var(--accent);
  color:#fff}
.chip:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
section{background:var(--card);border:1px solid var(--line);border-radius:6px;
  padding:16px;margin-bottom:18px}
section h2{font-size:12px;text-transform:uppercase;letter-spacing:.08em;
  color:var(--muted);margin:0 0 12px}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:7px 10px;text-align:right;white-space:nowrap;
  border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}
th{font-size:11px;text-transform:uppercase;letter-spacing:.05em;
  color:var(--muted);font-weight:600;cursor:pointer;user-select:none}
th:first-child,td:first-child{text-align:left;position:sticky;left:0;
  background:var(--card)}
tbody tr:last-child td{border-bottom:0}
tfoot td{font-weight:700;border-top:2px solid var(--line);border-bottom:0}
.tag{display:inline-block;padding:1px 7px;border-radius:999px;font-size:11px}
.tag.ok{background:color-mix(in srgb,var(--ok) 15%,transparent);color:var(--ok)}
.tag.warn{background:color-mix(in srgb,var(--warn) 18%,transparent);color:var(--warn)}
.tag.bad{background:color-mix(in srgb,var(--bad) 15%,transparent);color:var(--bad)}
svg{display:block;width:100%;height:190px}
.foot{color:var(--muted);font-size:12px;margin-top:26px}
@media (max-width:620px){.kpi b{font-size:18px}}
"""

JS = """
const money = n => n.toLocaleString('en-IN',{maximumFractionDigits:0});
// Channel names arrive from an upstream feed, so they are untrusted input
// wherever they reach innerHTML.
const esc = s => String(s).replace(/[&<>"']/g,
  c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const state = {channels:new Set(DATA.channels)};

function rows(){ return DATA.rows.filter(r => state.channels.has(r.c)); }

function byChannel(){
  const m = new Map();
  for (const r of rows()){
    const e = m.get(r.c) || {channel:r.c, units:0, mtd:0, last:'', drr:0};
    e.units += r.u; e.mtd += r.v;
    if (r.d > e.last) e.last = r.d;
    m.set(r.c, e);
  }
  // Run rate from each channel's own trailing seven days, never the calendar.
  for (const e of m.values()){
    const cut = new Date(e.last); cut.setDate(cut.getDate() - 6);
    const iso = cut.toISOString().slice(0,10);
    e.drr = rows().filter(r => r.c === e.channel && r.d >= iso)
                  .reduce((s,r) => s + r.v, 0) / 7;
    const meta = DATA.meta[e.channel] || {};
    e.behind = meta.days_behind ?? 0;
    e.target = meta.target ?? null;
    e.projection = e.mtd + e.drr * (DATA.period.days_left + e.behind);
  }
  const out = [...m.values()].sort((a,b) => b.mtd - a.mtd);
  const total = out.reduce((s,e) => s + e.mtd, 0) || 1;
  out.forEach(e => {
    e.share = e.mtd / total * 100;
    const pro = e.target == null ? null
      : e.target * (DATA.period.days_elapsed / DATA.period.days_total);
    e.ach = pro ? e.mtd / pro * 100 : null;
  });
  return out;
}

function byDate(){
  const m = new Map();
  for (const r of rows()){
    const e = m.get(r.d) || {date:r.d, units:0, value:0};
    e.units += r.u; e.value += r.v; m.set(r.d, e);
  }
  const out = [...m.values()].sort((a,b) => a.date < b.date ? -1 : 1);
  let cu = 0, cv = 0;
  out.forEach(e => { cu += e.units; cv += e.value; e.ucum = cu; e.vcum = cv; });
  return out;
}

function renderKpis(ch){
  const mtd = ch.reduce((s,e) => s + e.mtd, 0);
  const units = ch.reduce((s,e) => s + e.units, 0);
  const drr = ch.reduce((s,e) => s + e.drr, 0);
  const proj = ch.reduce((s,e) => s + e.projection, 0);
  const tgt = ch.reduce((s,e) => s + (e.target || 0), 0);
  const cards = [
    ['Net value MTD', money(mtd)],
    ['Units MTD', money(units)],
    ['Daily run rate', money(drr)],
    ['Month projection', money(proj)],
  ];
  if (tgt) cards.push(['Projected vs target', (proj / tgt * 100).toFixed(1) + '%']);
  cards.push([`Day ${DATA.period.days_elapsed} of ${DATA.period.days_total}`,
              DATA.period.days_left + ' left']);
  document.getElementById('kpis').innerHTML = cards.map(
    ([l,v]) => `<div class="kpi"><b>${v}</b><span>${l}</span></div>`).join('');
}

function tag(behind){
  if (behind <= 0) return '<span class="tag ok">current</span>';
  if (behind <= 2) return `<span class="tag warn">${behind}d behind</span>`;
  return `<span class="tag bad">${behind}d behind</span>`;
}

function renderChannels(ch){
  const hasT = ch.some(e => e.target != null);
  const head = ['Channel','Units','Net MTD','Run rate','Projection','Share %']
    .concat(hasT ? ['Target','Ach %'] : []).concat(['Data']);
  const body = ch.map(e => `<tr>
      <td>${esc(e.channel)}</td><td>${money(e.units)}</td><td>${money(e.mtd)}</td>
      <td>${money(e.drr)}</td><td>${money(e.projection)}</td>
      <td>${e.share.toFixed(1)}</td>
      ${hasT ? `<td>${e.target == null ? '--' : money(e.target)}</td>
                <td>${e.ach == null ? '--' : e.ach.toFixed(1)}</td>` : ''}
      <td>${tag(e.behind)}</td></tr>`).join('');
  const t = {
    u: ch.reduce((s,e) => s+e.units,0), m: ch.reduce((s,e) => s+e.mtd,0),
    d: ch.reduce((s,e) => s+e.drr,0), p: ch.reduce((s,e) => s+e.projection,0),
    g: ch.reduce((s,e) => s+(e.target||0),0),
  };
  document.getElementById('channels').innerHTML =
    `<table><thead><tr>${head.map(h => `<th>${h}</th>`).join('')}</tr></thead>
     <tbody>${body}</tbody>
     <tfoot><tr><td>Total</td><td>${money(t.u)}</td><td>${money(t.m)}</td>
     <td>${money(t.d)}</td><td>${money(t.p)}</td><td>100.0</td>
     ${hasT ? `<td>${money(t.g)}</td><td></td>` : ''}<td></td></tr></tfoot></table>`;
}

function renderDates(dt){
  const body = dt.map(e => `<tr><td>${e.date}</td><td>${money(e.units)}</td>
      <td>${money(e.ucum)}</td><td>${money(e.value)}</td>
      <td>${money(e.vcum)}</td></tr>`).join('');
  document.getElementById('dates').innerHTML =
    `<table><thead><tr><th>Date</th><th>Units</th><th>Units cum.</th>
     <th>Net value</th><th>Net cum.</th></tr></thead><tbody>${body}</tbody></table>`;
}

function renderChart(dt){
  const W = 1000, H = 190, pad = 26;
  if (!dt.length){ document.getElementById('chart').innerHTML = ''; return; }
  const maxV = Math.max(...dt.map(e => e.value)) || 1;
  const maxC = Math.max(...dt.map(e => e.vcum)) || 1;
  const bw = (W - pad*2) / dt.length;
  const bars = dt.map((e,i) => {
    const h = (e.value / maxV) * (H - pad*2);
    return `<rect x="${pad + i*bw + bw*0.15}" y="${H - pad - h}"
      width="${bw*0.7}" height="${h}" fill="var(--accent)" opacity="0.55">
      <title>${e.date}  ${money(e.value)}</title></rect>`;
  }).join('');
  const pts = dt.map((e,i) =>
    `${pad + i*bw + bw/2},${H - pad - (e.vcum/maxC)*(H - pad*2)}`).join(' ');
  document.getElementById('chart').innerHTML =
    `<svg viewBox="0 0 ${W} ${H}" role="img"
       aria-label="Daily net value with cumulative line">
      <line x1="${pad}" y1="${H-pad}" x2="${W-pad}" y2="${H-pad}"
            stroke="var(--line)"/>
      ${bars}
      <polyline points="${pts}" fill="none" stroke="var(--accent)"
                stroke-width="2"/>
     </svg>`;
}

function draw(){
  const ch = byChannel(), dt = byDate();
  renderKpis(ch); renderChannels(ch); renderDates(dt); renderChart(dt);
}

document.getElementById('filters').addEventListener('click', ev => {
  const btn = ev.target.closest('.chip'); if (!btn) return;
  const name = btn.dataset.channel;
  if (name === '__all__'){
    state.channels = new Set(DATA.channels);
  } else if (state.channels.has(name) && state.channels.size > 1){
    state.channels.delete(name);
  } else {
    state.channels.add(name);
  }
  document.querySelectorAll('#filters .chip[data-channel]').forEach(b => {
    if (b.dataset.channel !== '__all__')
      b.setAttribute('aria-pressed', state.channels.has(b.dataset.channel));
  });
  draw();
});

draw();
"""


def _chips(channels: list[str]) -> str:
    out = [
        '<button class="chip" data-channel="__all__" aria-pressed="false">All</button>'
    ]
    for name in channels:
        safe = html.escape(name)
        out.append(
            f'<button class="chip" data-channel="{safe}" aria-pressed="true">{safe}</button>'
        )
    return "".join(out)


def render(
    feed: pd.DataFrame,
    channels: pd.DataFrame,
    dates: pd.DataFrame,
    head: dict,
    tie,
    title: str,
    value_col: str = "net_value",
) -> str:
    """Build the self-contained reporting page."""
    grain = (
        feed.assign(date=pd.to_datetime(feed["date"]).dt.strftime("%Y-%m-%d"))
        .groupby(["date", "channel"], as_index=False)
        .agg(u=("units", "sum"), v=(value_col, "sum"))
        .rename(columns={"date": "d", "channel": "c"})
    )
    meta = {
        row["channel"]: {
            "days_behind": int(row["days_behind"]),
            "target": None if pd.isna(row.get("target")) else float(row["target"]),
        }
        for _, row in channels.iterrows()
    }
    payload = {
        "rows": grain.to_dict(orient="records"),
        "channels": sorted(grain["c"].unique().tolist()),
        "meta": meta,
        "period": {
            "days_elapsed": head["days_elapsed"],
            "days_total": head["days_total"],
            "days_left": head["days_left"],
        },
    }
    # The payload is embedded inside a <script> block, so any "</" in the data
    # -- a channel literally named "</script>" -- would close the tag early and
    # execute whatever followed. Escaping the sequence keeps it valid JSON and
    # inert HTML. Browsers parse "<\\/" in a string exactly as "</".
    payload_json = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    cls = "ok" if tie.ok else "bad"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<style>{CSS}</style></head>
<body><div class="wrap">
<h1>{html.escape(title)}</h1>
<p class="sub">{head['month']} &middot; data to {head['as_of']} &middot;
day {head['days_elapsed']} of {head['days_total']}</p>
<div class="banner {cls}">{html.escape(tie.banner())}
&mdash; totals recomputed independently from the source feed, the channel grid,
the date grid and the KPI row before this page was written.</div>
<div class="kpis" id="kpis"></div>
<div class="filters" id="filters"><span class="lbl">Channels</span>
{_chips(payload['channels'])}</div>
<section><h2>Daily net value, with cumulative</h2><div id="chart"></div></section>
<section><h2>By channel</h2><div class="scroll" id="channels"></div></section>
<section><h2>By date &mdash; per day and running total</h2>
<div class="scroll" id="dates"></div></section>
<p class="foot">Generated by marketplace-reporting-dashboard. Every view on this
page is computed from one embedded dataset, so a filtered view cannot disagree
with an unfiltered one.</p>
</div>
<script>const DATA = {payload_json};</script>
<script>{JS}</script>
</body></html>
"""


def write(page: str, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path

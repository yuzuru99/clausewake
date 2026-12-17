"""Render the public showcase page from saved Colusa eval results (no API calls)."""
from html import escape
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PACKET = ROOT / 'packets' / 'colusa'
SAMPLE_URLS = ('https://webapp1.sanantonio.gov/RFPFiles/IFB_5430_202403291140060.pdf\n'
               'https://webapp1.sanantonio.gov/RFPFiles/IFB_5430_202404250500040.pdf')
COLUSA_URLS = [
    'https://cityofcolusa.com/wp-content/uploads/2026/07/Volume-1-Contract-Documents.pdf',
    'https://cityofcolusa.com/wp-content/uploads/2026/07/Volume-2-Technical-Specifications.pdf',
    'https://cityofcolusa.com/wp-content/uploads/2026/08/Addendum-No.1-Items.pdf',
]


def source_urls():
    urls = {Path(u.strip()).name: u.strip() for u in (PACKET / 'SOURCES.txt').read_text().splitlines() if u.strip()}
    docs = json.loads((PACKET / 'documents.json').read_text())
    return docs, {d: urls[name] for d, name in docs.items()}


def link(cite, docs, urls):
    d, p = cite.get('document'), cite.get('page')
    return (f'<a href="{escape(urls[d])}#page={p}" target="_blank" rel="noopener noreferrer">'
            f'{escape(docs[d].removesuffix(".pdf").replace("-", " "))} · p.{p} ↗</a>')


def qa_rows(docs, urls):
    questions = {q['id']: q for q in json.loads((ROOT / 'eval' / 'colusa_questions.json').read_text())}
    latest = {}
    for line in (ROOT / 'eval' / 'results' / 'colusa.jsonl').open():
        r = json.loads(line)
        if 'error' not in r:
            latest[(r['question_id'], r['arm'])] = r
    rows = []
    score = {arm: sum(latest[(qid, arm)]['correct'] for qid in questions)
             for arm in ('full', 'retrieval', 'dense', 'hybrid')}
    for qid, q in questions.items():
        cells = []
        for arm in ('full', 'retrieval'):
            r = latest[(qid, arm)]
            mark = '<span class="ok">✓</span>' if r['correct'] else '<span class="bad">✗ superseded</span>'
            cites = ' '.join(link(c, docs, urls) for c in r['answer'].get('citations', [])[:2])
            label = 'Full packet' if arm == 'full' else 'Top-8 retrieval'
            cells.append(f'<td data-arm="{label}">{mark} {escape(str(r["answer"].get("current_value", "")))}<div class="cite">{cites}</div></td>')
        rows.append(f'<tr><th scope="row">{escape(q["question"])}</th>{"".join(cells)}</tr>')
    return rows, score, len(questions)


def ripple(docs, urls):
    runs = {arm: json.loads((ROOT / 'eval' / 'results' / f'colusa-ripple-{arm}.json').read_text())
            for arm in ('full', 'retrieval')}
    items = []
    for f in runs['full']['findings']:
        s, a = f['stale_text'], f['addendum_text']
        items.append(f'<li><strong>{escape(f["issue"])}</strong>'
                     f'<blockquote>{escape(s["quote"])}</blockquote><div class="cite">Still says: {link(s, docs, urls)}'
                     f' · Changed by: {link(a, docs, urls)}</div></li>')
    return items, {k: len(v['findings']) for k, v in runs.items()}, runs['full']


def main(api='', out=ROOT / 'showcase.html'):
    """api: backend origin for a static copy (e.g. Vercel); empty when served by service.py."""
    docs, urls = source_urls()
    rows, score, n = qa_rows(docs, urls)
    items, counts, full = ripple(docs, urls)
    pages = full['pages_sent']
    tokens = full['prompt_tokens']
    html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ClauseWake · What changed in this 856-page tender?</title>
<style>
:root{{color-scheme:light dark;--ok:light-dark(#0a7a4f,#5fd39b);--bad:light-dark(#b3261e,#ff8a80);--mut:light-dark(#4a5d61,#b3c6c8);--line:light-dark(#c9d4d3,#33474b);--acc:light-dark(#006a5e,#6fd6c2)}}
*{{box-sizing:border-box}}body{{margin:0;background:light-dark(#f4f7f6,#0f191d);color:light-dark(#142427,#ecf5f2);font:16px/1.55 system-ui,sans-serif}}
main{{max-width:72rem;margin:auto;padding:clamp(1rem,4vw,3rem)}}header{{display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap;border-bottom:1px solid var(--line);padding-bottom:.8rem}}
.brand{{font-weight:850;font-size:1.3rem;letter-spacing:-.03em}}.badge{{border:1px solid var(--acc);color:var(--acc);border-radius:2rem;padding:.2rem .8rem;font-size:.82rem;font-weight:650}}
h1{{font-size:clamp(1.8rem,5vw,3rem);line-height:1.08;letter-spacing:-.045em;margin:1.4rem 0 .5rem}}.lede{{color:var(--mut);max-width:65ch}}
.stats{{display:flex;gap:2.5rem;flex-wrap:wrap;margin:1.6rem 0;padding:1rem 0;border-block:1px solid var(--line)}}.stat b{{display:block;font-size:2.2rem;letter-spacing:-.04em;line-height:1.1}}.stat span{{color:var(--mut);font-size:.9rem}}
h2{{font-size:1.35rem;letter-spacing:-.02em;margin:2.4rem 0 .4rem}}.note{{color:var(--mut);font-size:.92rem;max-width:75ch}}
table{{width:100%;border-collapse:collapse;margin-top:1rem;font-size:.93rem}}th,td{{text-align:left;vertical-align:top;padding:.7rem .5rem;border-bottom:1px solid var(--line)}}thead th{{color:var(--mut);font-weight:600;font-size:.85rem}}tbody th{{font-weight:600;width:28%}}
.ok{{color:var(--ok);font-weight:800}}.bad{{color:var(--bad);font-weight:800}}.cite{{font-size:.8rem;margin-top:.3rem;color:var(--mut)}}a{{color:light-dark(#005c87,#8ed3ff)}}
#try{{border:1px solid var(--line);border-radius:.6rem;padding:0 1rem 1rem;margin-top:1.5rem}}
textarea{{width:100%;font:13px/1.5 ui-monospace,monospace;padding:.6rem;border:1px solid var(--line);border-radius:.4rem;background:transparent;color:inherit}}
.row{{display:flex;gap:.7rem;align-items:center;flex-wrap:wrap;margin-top:.6rem}}button{{font:inherit;font-weight:650;padding:.5rem 1rem;border-radius:.4rem;border:1px solid var(--acc);background:var(--acc);color:light-dark(#fff,#0f191d);cursor:pointer}}
button.ghost{{background:transparent;color:var(--acc)}}button:disabled{{opacity:.5;cursor:wait}}#status{{color:var(--mut);font-size:.9rem}}.now{{margin:.2rem 0}}li.empty{{list-style:none;margin-left:-1.3rem;color:var(--mut)}}
ol{{padding-left:1.3rem}}li{{margin:.9rem 0}}blockquote{{margin:.35rem 0;border-left:3px solid var(--acc);padding:.2rem .7rem;font-size:.9rem;overflow-wrap:anywhere}}
@media(max-width:720px){{table,thead,tbody,tr,th,td{{display:block}}thead{{display:none}}tbody th{{width:auto;border:0;padding-bottom:0}}td::before{{content:attr(data-arm);display:block;color:var(--mut);font-size:.78rem}}}}
</style></head><body><main>
<header><span class="brand">ClauseWake</span><span class="badge">Live results from SubQ Savant · every quote verified on its PDF page</span></header>
<h1>What changed in this 856-page tender?</h1>
<p class="lede">City of Colusa, California · Will S. Green Avenue Pump Station (City Project 2026-020). Savant read the contract documents, the 630-page technical specifications, Addendum 1 and five revised sections in a single request, then reported what is in force now and where the packet still says otherwise.</p>
<div class="stats"><div class="stat"><b>{pages}</b><span>pages in one request</span></div><div class="stat"><b>{tokens/1000:.0f}k</b><span>input tokens</span></div>
<div class="stat"><b>{score["full"]}/{n}</b><span>correct with full packet</span></div><div class="stat"><b>{max(score["retrieval"], score["dense"], score["hybrid"])}/{n}</b><span>best top-8 retrieval</span></div>
<div class="stat"><b>{counts["full"]} vs {counts["retrieval"]}</b><span>stale passages found</span></div></div>
<section id="try"><h2>Try it on your own tender</h2>
<p class="note">Paste public links to the PDFs in a packet, one per line, or upload the files from your computer: the base documents and any addenda or amendments. Savant reads them all in one request and reports what changed. Only changes whose quotes are found on the cited page are shown. Text PDFs only; up to 10 files.</p>
<textarea id="urls" rows="4" spellcheck="false">{escape(SAMPLE_URLS)}</textarea>
<div class="row"><button id="go" type="button">Analyze with Savant</button>
<button id="colusa" type="button" class="ghost">Load the 856-page Colusa packet</button></div>
<div class="row"><span class="note">Site blocks downloads, or files on your computer? Upload the PDFs instead:</span>
<input id="files" type="file" accept="application/pdf,.pdf" multiple>
<button id="upload" type="button" class="ghost">Analyze uploaded PDFs</button></div>
<div class="row"><span id="status" role="status"></span></div>
<ol id="out"></ol></section>
<h2>Same model, same prompt, different context</h2>
<p class="note">Each question has a manually verified answer. "Full packet" sends all {pages} pages; "Top-8 retrieval" sends the 8 pages a BM25 search ranks highest. Retrieval failures returned the value the addendum had already replaced. Stronger retrieval does not close the gap: embedding search (bge-small) scored {score["dense"]}/{n} and hybrid BM25 + embedding scored {score["hybrid"]}/{n}.</p>
<table><thead><tr><th>Question</th><th>Full packet</th><th>Top-8 retrieval</th></tr></thead><tbody>
{"".join(rows)}
</tbody></table>
<h2>Where the packet still contradicts Addendum 1</h2>
<p class="note">Full-packet scan: {counts["full"]} findings, each with a verified quote of the stale text and of the addendum. Two are inconsistencies the addendum itself never mentions: the technical specifications still allow "365 working days" while the contract now says 365 calendar days, and the geotechnical report is still called Appendix B although Addendum 1 assigns Appendix B to City Standard Details. The scan is not exhaustive; at least one further Appendix B reference (Volume 2, p.115) was missed.</p>
<ol>{"".join(items)}</ol>
<p class="note">Excluded: the revised bid schedule and the Q&amp;A log are scanned images without a text layer. ClauseWake does not OCR.</p>
</main>
<script>
const API = {json.dumps(api.rstrip("/"))};
const $ = id => document.getElementById(id);
const COLUSA = {json.dumps(COLUSA_URLS)};
$("colusa").onclick = () => {{ $("urls").value = COLUSA.join("\\n"); }};
function el(tag, cls, text) {{ const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }}
function render(job) {{
  const out = $("out"); out.replaceChildren();
  for (const c of job.changes) {{
    const li = el("li"); li.append(el("strong", null, c.title));
    li.append(el("div", "now", "Now: " + c.after + (c.before ? "   (was: " + c.before + ")" : "")));
    for (const q of c.citations) {{
      li.append(el("blockquote", null, q.quote));
      const src = job.documents[q.document] || "";
      const d = el("div", "cite");
      if (src.startsWith("http")) {{
        const a = el("a", null, "Document " + q.document.slice(1) + " · p." + q.page + " ↗");
        a.href = src + "#page=" + q.page; a.target = "_blank"; a.rel = "noopener noreferrer"; d.append(a);
      }} else {{
        d.textContent = src.replace(/^upload:/, "") + " · p." + q.page;
      }}
      li.append(d);
    }}
    out.append(li);
  }}
  $("status").textContent = job.changes.length + " verified changes from " + job.pages + " pages in " + job.seconds + " s" +
    (job.dropped_unverified ? " · " + job.dropped_unverified + " dropped (quote not found on page)" : "");
  if (!job.changes.length) {{
    out.append(el("li", "empty", job.dropped_unverified
      ? "Savant proposed changes, but none of their quotes could be found on the cited pages, so nothing is shown."
      : "Savant read every page and found no amendment, addendum or superseded provision. ClauseWake compares base " +
        "documents with the documents that change them: add the addendum or amendment PDFs alongside the original."));
  }}
}}
async function poll(id) {{
  const job = await (await fetch(API + "/jobs/" + id)).json();
  $("status").textContent = job.step || job.error || "";
  if (job.status === "done") {{ render(job); $("go").disabled = false; $("upload").disabled = false; }}
  else if (job.status === "failed" || job.error) {{ $("go").disabled = false; $("upload").disabled = false; }}
  else setTimeout(() => poll(id), 3000);
}}
$("upload").onclick = async () => {{
  const chosen = [...$("files").files];
  if (!chosen.length) {{ $("status").textContent = "Choose one or more PDF files first."; return; }}
  const form = new FormData(); chosen.forEach(f => form.append("file", f, f.name));
  $("go").disabled = true; $("upload").disabled = true; $("out").replaceChildren(); $("status").textContent = "Uploading…";
  try {{
    const r = await fetch(API + "/analyze-files", {{method: "POST", body: form}});
    const body = await r.json();
    if (!r.ok) {{ $("status").textContent = body.error; $("go").disabled = false; $("upload").disabled = false; return; }}
    poll(body.job);
  }} catch (e) {{ $("status").textContent = "Upload failed: " + e.message; $("go").disabled = false; $("upload").disabled = false; }}
}};
$("go").onclick = async () => {{
  $("go").disabled = true; $("out").replaceChildren(); $("status").textContent = "Submitting…";
  try {{
    const r = await fetch(API + "/analyze", {{method: "POST", headers: {{"Content-Type": "application/json"}},
      body: JSON.stringify({{urls: $("urls").value.split(/\\s+/).filter(Boolean)}})}});
    const body = await r.json();
    if (!r.ok) {{ $("status").textContent = body.error; $("go").disabled = false; return; }}
    poll(body.job);
  }} catch (e) {{ $("status").textContent = "Request failed: " + e.message; $("go").disabled = false; }}
}};
</script></body></html>'''
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding='utf-8')
    print(f'{out.name} written (api={api or "same origin"}):', score, counts)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Render the ClauseWake showcase page.')
    parser.add_argument('--api', default='', help='Backend origin for a static deploy, e.g. https://clausewake.up.railway.app')
    parser.add_argument('--out', type=Path, default=ROOT / 'showcase.html')
    args = parser.parse_args()
    main(args.api, args.out)

# ClauseWake

**Find out what is actually in force in a tender packet, and where the packet still says otherwise.**

Public tenders arrive as hundreds of pages of contract documents and specifications, followed by addenda that replace a date here, a percentage there, and whole specification sections elsewhere. Bidders who read the original text instead of the amendment submit non-responsive bids. ClauseWake sends the entire packet to [SubQ Savant](https://subq.ai) in one request, asks what is in force now, and rejects any answer whose quotations cannot be found verbatim on the cited PDF page.

Built with SubQ Savant (`subq-savant-1.4`) for the [Contextmaxxing competition](https://subq.ai/contextmax). #BuiltWithSavant

![Savant got 10/10 with the whole 856-page tender; top-8 search scored 7/10 at best](media/clausewake-results.png)

**Live demo:** https://clausewake.vercel.app (mirror: https://huggingface.co/spaces/zuruyu/clausewake) · Demo video with narration: [media/clausewake-demo.mp4](media/clausewake-demo.mp4) (41 s).

## Try it on any tender

The demo page has a **Try it on your own tender** box: paste public links to a packet's PDFs, or upload the PDFs from your computer (base documents plus addenda, up to 10 files; uploads also work for sites that block downloads from foreign servers). ClauseWake reads them, sends every page to Savant in one request, and shows each change with its quotes linked to the source page. Changes whose quotes are not found on the cited page are dropped and counted, never shown.

Guards on the public endpoint: http(s) only, every hostname and redirect must resolve to a public address (no internal or metadata IPs), files must start with `%PDF`, 60 MB per file and 150 MB per packet, 2,500 text pages, one analysis at a time with a short queue, one submission per client every 30 seconds, and identical link sets reuse the cached result.

## Results on a real 856-page tender

Packet: City of Colusa, California, Will S. Green Avenue Pump Station (City Project 2026-020). Volume 1 Contract Documents (176 pages), Volume 2 Technical Specifications (630 pages), Addendum 1 and five revised specification sections. About **485,000 input tokens**, answered in roughly 13 seconds per question.

**Question answering.** Ten questions, each with an answer checked by hand against the PDFs (`eval/colusa_questions.json`). Same model, same prompt, same citation check; only the context differs.

| Context sent to Savant | Correct current answer | Quotes verified |
| --- | --- | --- |
| Full packet, 856 pages | **10 / 10** | 10 / 10 |
| Top 8 pages by BM25 retrieval | 7 / 10 | 10 / 10 |
| Top 8 pages by embedding search (bge-small-en-v1.5, 1,200-char chunks) | 5 / 10 | 10 / 10 |
| Top 8 pages by hybrid BM25 + embedding (reciprocal rank fusion) | 7 / 10 | 10 / 10 |

All three BM25 failures returned the value the addendum had already replaced: the old question deadline (August 7 instead of August 14), "365 *working* days" instead of 365 calendar days, and a supplier listing the addendum says is no longer required. Retrieval found the original clause and missed the amendment that overrides it, because the two live in different documents with different wording. Embedding and hybrid retrieval fail the same way: they either return the superseded value (40% self-performance, 150 working days, the old supplier rule) or report that the answer is not in the pages they were given. Better retrieval does not fix this; seeing the whole packet does.

**Stale-text scan.** Savant was asked to list every passage outside the addendum that still states a superseded value or now conflicts with it.

| Context | Findings with both quotes verified |
| --- | --- |
| Full packet | **17** |
| Retrieval (addendum + top 3 pages per addendum item, 23 pages) | 11 |

The full-packet scan surfaced two problems Addendum 1 never mentions:

- Volume 2 still gives the contractor **365 working days**, while the amended agreement says **365 calendar days**.
- Volume 2 still calls the geotechnical report **Appendix B**, but Addendum 1 adds a new Appendix B, City Standard Details. The geotechnical report is Appendix A.

Limits, stated plainly: the scan is not exhaustive (both arms missed the Appendix B reference on Volume 2 page 115); ten questions is a small evaluation; the bid schedule and Q&A log in this packet are scanned images and were excluded because ClauseWake does not OCR. A verified quote proves the text exists on that page, not that every interpretation built on it is right.

Raw outputs: `eval/results/`. Live demo page: `showcase.html`, served at `/`.

## Why this needs long context

The answer to "what is in force?" depends on two passages that can be hundreds of pages apart and share few words: the original clause and the addendum line that replaces it. Retrieval ranks pages by similarity to the question, so it reliably finds the original clause and often misses the amendment. Finding text that is *still wrong* is harder again: there is no query to retrieve with until you already know what the conflict is. Savant reads all 856 pages at once, so it can see both sides of every change.

## Savant's role

Savant does all of the reading and reasoning: it receives every page of the packet as page-tagged text, decides which provisions an addendum supersedes, and returns JSON with verbatim quotes. ClauseWake itself only extracts text, builds the request, and verifies each quote against the cited page. The retrieval baseline uses the same Savant model, so the comparison isolates the effect of context.

## Run it

```sh
python -m pip install -r requirements.txt tqdm
export SUBQ_API_KEY=...                      # from console.subq.ai

(cd packets/colusa && xargs -n1 curl -fsSLO < SOURCES.txt)   # public PDFs, ~37 MB
python extract_packet.py packets/colusa      # page text cache (pages.jsonl is committed)
python eval/run_context_eval.py packets/colusa eval/colusa_questions.json
python eval/run_ripple_scan.py packets/colusa D3
python render_showcase.py                    # rebuild showcase.html
```

The PDFs are public; their source URLs are in `packets/colusa/SOURCES.txt`. Use the same layout for another tender: put the PDFs in `packets/<name>/`, list them in `ORDER.txt`, and write questions with checked answers.

Tests (offline, Savant mocked): `python -m unittest -v`.

## Serve the demo

```sh
python -m pip install -r requirements-service.txt
gunicorn --bind 127.0.0.1:8080 service:app   # or: docker build -t clausewake . && docker run -p 7860:7860 clausewake
```

`GET /` serves the showcase from saved results. `POST /analyze` with `{"urls": [...]}`, or `POST /analyze-files` with PDFs as `multipart/form-data`, starts a live analysis and returns a job id; `GET /jobs/<id>` reports progress and results. Live analysis needs `SUBQ_API_KEY` set as a runtime secret (`docker run -e SUBQ_API_KEY=...`); without it `/analyze` returns 503 and the saved results still work.

To host it on Hugging Face Spaces, with an optional static copy of the showcase on Vercel, see [DEPLOY.md](DEPLOY.md).

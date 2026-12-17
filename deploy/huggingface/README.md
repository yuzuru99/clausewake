---
title: ClauseWake
emoji: 📑
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
short_description: What tender addenda changed, via SubQ Savant
---

# ClauseWake

ClauseWake reads a whole tender or contract packet with SubQ Savant, then reports which requirements an addendum changed and where the packet still states the old value. Every quotation is checked against the cited PDF page before it is shown.

Paste PDF links or upload PDFs on the page. Live analysis needs the `SUBQ_API_KEY` secret set in this Space's settings.

Source code and evaluation: https://github.com/yuzuru99/clausewake

"""Static charts of the phase 4 retrieval results (inline SVG, no plotting dependency).

    python eval/phase4_charts.py   ->  eval/results/phase4/charts.html
"""

import html
import json
from pathlib import Path

RESULTS = Path("eval/results/phase4")
MODES = ("vector", "bm25", "hybrid-rrf", "hybrid")
LABELS = {"vector": "Dense (MiniLM)", "bm25": "BM25", "hybrid-rrf": "Hybrid RRF", "hybrid": "Hybrid + ID filter"}
COLORS = {"vector": "#2a78d6", "bm25": "#eb6834", "hybrid-rrf": "#1baf7a", "hybrid": "#eda100"}  # validated slots 1-4


def load(dataset: str, mode: str) -> dict:
    return json.loads((RESULTS / f"retrieval_{dataset}" / f"retrieval_results_{mode}.json").read_text(encoding="utf-8"))


def bars(title: str, groups: list[tuple[str, dict[str, float]]], vmax: float, unit: str = "", fmt="{:.3f}") -> str:
    """Grouped vertical bars: one group per metric/dataset, one bar per mode; every bar labelled."""
    w, h, left, top, bottom = 760, 260, 40, 30, 40
    group_w = (w - left - 10) / len(groups)
    bar_w = min(26, (group_w - 24) / len(MODES) - 2)
    plot_h = h - top - bottom
    out = [(f'<figure><figcaption>{html.escape(title)}</figcaption>'
           f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{html.escape(title)}">')]
    for frac in (0, 0.5, 1):
        y = top + plot_h * (1 - frac)
        out.append(f'<line x1="{left}" x2="{w - 10}" y1="{y}" y2="{y}" class="grid"/>'
                   f'<text x="{left - 6}" y="{y + 4}" class="axis" text-anchor="end">{fmt.format(vmax * frac)}</text>')
    for g, (name, values) in enumerate(groups):
        x0 = left + g * group_w + (group_w - len(MODES) * (bar_w + 2)) / 2
        for i, mode in enumerate(MODES):
            v = values[mode]
            bh = plot_h * v / vmax
            x, y = x0 + i * (bar_w + 2), top + plot_h - bh
            r = min(4, bh / 2)
            # rounded data end, square at the baseline
            path = (f"M{x},{top + plot_h} V{y + r} Q{x},{y} {x + r},{y} H{x + bar_w - r} "
                    f"Q{x + bar_w},{y} {x + bar_w},{y + r} V{top + plot_h} Z")
            out.append(f'<path d="{path}" fill="{COLORS[mode]}"><title>{LABELS[mode]} · {html.escape(name)}: '
                       f'{fmt.format(v)}{unit}</title></path>'
                       f'<text x="{x + bar_w / 2}" y="{y - 4}" class="val" text-anchor="middle">{fmt.format(v)}</text>')
        out.append(f'<text x="{left + g * group_w + group_w / 2}" y="{h - 14}" class="axis" '
                   f'text-anchor="middle">{html.escape(name)}</text>')
    out.append("</svg></figure>")
    return "".join(out)


def main() -> None:
    data = {(d, m): load(d, m) for d in ("main", "heldout") for m in MODES}

    def metric(d, key):
        return {m: (data[(d, m)]["summary"]["extended"]["overall"] if key == "precision@5"
                    else data[(d, m)]["summary"]["overall"])[key] for m in MODES}

    def lat(d, key):
        return {m: data[(d, m)]["summary"]["extended"]["latency_ms"][key] for m in MODES}

    charts = [
        bars("Recall@5 and MRR — main set (58 answerable) and held-out set (32 answerable)", [
            ("Recall@5 · main", metric("main", "recall@5")), ("MRR · main", metric("main", "mrr")),
            ("Recall@5 · held-out", metric("heldout", "recall@5")), ("MRR · held-out", metric("heldout", "mrr")),
        ], 1.0),
        bars("Recall@1 and Precision@5 (P@5 is capped near 0.2-0.4: 1-2 relevant chunks per question)", [
            ("Recall@1 · main", metric("main", "recall@1")), ("P@5 · main", metric("main", "precision@5")),
            ("Recall@1 · held-out", metric("heldout", "recall@1")), ("P@5 · held-out", metric("heldout", "precision@5")),
        ], 1.0),
        bars("Search latency after the first query (ms, encoding + Qdrant + BM25; main set)", [
            ("p50", lat("main", "following_p50")), ("p95", lat("main", "following_p95")),
            ("first query", lat("main", "first")),
        ], 160, " ms", "{:.0f}"),
    ]
    legend = "".join(f'<span><i style="background:{COLORS[m]}"></i>{LABELS[m]}</span>' for m in MODES)
    rows = "".join(
        f"<tr><td>{d}</td><td>{LABELS[m]}</td>" + "".join(
            f"<td>{v:.3f}</td>" for v in (metric(d, 'recall@1')[m], metric(d, 'recall@3')[m], metric(d, 'recall@5')[m],
                                         metric(d, 'precision@5')[m], metric(d, 'mrr')[m]))
        + f"<td>{lat(d, 'following_p50')[m]:.1f}</td><td>{lat(d, 'following_p95')[m]:.1f}</td></tr>"
        for d in ("main", "heldout") for m in MODES)
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>GrantPilot retrieval — phase 4</title>
<style>
body{{font:14px/1.5 system-ui,sans-serif;background:#fcfcfb;color:#0b0b0b;max-width:820px;margin:2rem auto;padding:0 1rem}}
figure{{margin:1.5rem 0}} figcaption{{font-weight:600;margin-bottom:.25rem}} svg{{width:100%;height:auto}}
.grid{{stroke:#e4e3df;stroke-width:1}} .axis{{fill:#52514e;font-size:11px}} .val{{fill:#0b0b0b;font-size:10px}}
.legend span{{margin-right:1rem;white-space:nowrap}} .legend i{{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px}}
table{{border-collapse:collapse;font-size:12px;width:100%}} td,th{{border-bottom:1px solid #e4e3df;padding:3px 6px;text-align:right}}
td:nth-child(-n+2),th:nth-child(-n+2){{text-align:left}} p{{color:#52514e}}
</style>
<h1>Retrieval benchmark — phase 4 (measured {data[('main', 'hybrid')]['meta']['run_at'][:10]})</h1>
<p>Chunk-level relevance from the verbatim evidence of each question; unanswerable questions excluded. Source:
eval/results/phase4/retrieval_*/retrieval_results_*.json.</p>
<div class="legend">{legend}</div>
{''.join(charts)}
<h2>Table view</h2>
<table><tr><th>set</th><th>method</th><th>R@1</th><th>R@3</th><th>R@5</th><th>P@5</th><th>MRR</th><th>p50 ms</th><th>p95 ms</th></tr>{rows}</table>
</html>"""
    (RESULTS / "charts.html").write_text(page, encoding="utf-8")
    print(f"wrote {RESULTS / 'charts.html'}")


if __name__ == "__main__":
    main()

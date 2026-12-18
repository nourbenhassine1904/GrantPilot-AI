"""Export the real GrantPilot LangGraph (agent.build_graph) as Mermaid and as an offline HTML/SVG page.

No model, network or Qdrant call: the graph is compiled with the in-process MCP server (tool schemas only) and the
recorded Replay model, then read with get_graph(). Run: python eval/export_graph.py
Outputs: docs/graph/agent_graph.mmd, docs/graph/agent_graph.md (GitHub renders it), docs/graph/agent_graph.html.
"""

import asyncio
import html
from pathlib import Path

from mcp import Client

from grantpilot import mcp_server, replay
from grantpilot.agent import build_graph
from grantpilot.mcp_client import DEFAULT_DB, tool_specs

OUT = Path("docs/graph")


async def real_graph():
    async with Client(mcp_server.create_server(DEFAULT_DB)) as client:
        specs = await tool_specs(client)
        _, model = replay.recorded()  # binds the 6 tools; never called here
        return build_graph(client, model, specs).get_graph(), [s["function"]["name"] for s in specs]


def svg(graph) -> str:
    """Nodes in a column (start, model, tools, end); straight edges down, the tools -> model loop on the right."""
    order = ["__start__", "model", "tools", "__end__"]
    assert set(graph.nodes) == set(order), graph.nodes  # the drawing below is for this exact graph
    y = {n: 40 + i * 110 for i, n in enumerate(order)}
    label = {"__start__": "START", "__end__": "END", "model": "model · chat model with bound MCP tools",
             "tools": "tools · MCP calls, guards, passage budget"}
    parts = []
    for n in order:
        w = 120 if n.startswith("__") else 330
        parts.append(f'<rect x="{260 - w / 2}" y="{y[n]}" width="{w}" height="44" rx="{22 if n.startswith("__") else 10}" ' +
                     (f'class="term" fill="#152149"/>' if n.startswith("__") else
                      f'class="node" fill="#eef1ff" stroke="#4251c5" stroke-width="1.5"/>')
                     + f'<text x="260" y="{y[n] + 27}" text-anchor="middle" font-size="14" '
                       f'fill="{"#ffffff" if n.startswith("__") else "#151e39"}">{html.escape(label[n])}</text>')
    for e in graph.edges:
        dash = ' stroke-dasharray="6 5"' if e.conditional else ""
        text = "has tool calls" if (e.source, e.target) == ("model", "tools") else (
            "no tool call" if (e.source, e.target) == ("model", "__end__") else "")
        if y[e.target] > y[e.source]:
            x = 230 if e.target == "__end__" and e.source == "model" else 260
            if e.target == "__end__" and e.source == "model":  # skip over tools on the left
                parts.append(f'<path d="M95 {y["model"] + 22} C 20 {y["model"] + 60}, 20 {y["__end__"] - 20}, 200 '
                             f'{y["__end__"] + 22}" class="edge" fill="none" stroke="#586680" stroke-width="1.6"{dash} marker-end="url(#a)"/>'
                             f'<text x="2" y="{y["model"] + 2}" class="small" font-size="12" fill="#586680" text-anchor="start">{text}</text>')
            else:
                parts.append(f'<line x1="{x}" y1="{y[e.source] + 44}" x2="{x}" y2="{y[e.target] - 4}" class="edge" fill="none" stroke="#586680" stroke-width="1.6"{dash} '
                             f'marker-end="url(#a)"/>'
                             + (f'<text x="{x + 10}" y="{(y[e.source] + y[e.target]) / 2 + 30}" class="small" font-size="12" fill="#586680" '
                                f'text-anchor="start">{text}</text>' if text else ""))
        else:  # loop back: tools -> model
            parts.append(f'<path d="M425 {y[e.source] + 22} C 500 {y[e.source] + 22}, 500 {y[e.target] + 22}, 430 '
                         f'{y[e.target] + 22}" class="edge" fill="none" stroke="#586680" stroke-width="1.6"{dash} marker-end="url(#a)"/>'
                         f'<text x="505" y="{(y[e.source] + y[e.target]) / 2 + 26}" class="small" font-size="12" fill="#586680" text-anchor="start">tool results</text>')
    return ('<svg viewBox="0 0 640 480" role="img" aria-label="GrantPilot LangGraph agent graph">'
            '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
            '<path d="M0 0L10 5L0 10z" class="arrow" fill="#586680"/></marker></defs>' + "".join(parts) + "</svg>")


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>GrantPilot agent graph</title>
<style>
body{{font:15px system-ui,sans-serif;margin:2rem auto;max-width:860px;color:#151e39;background:#f6f8fc}}
svg{{width:100%;background:white;border:1px solid #dfe4ef;border-radius:12px}}
.node{{fill:#eef1ff;stroke:#4251c5;stroke-width:1.5}} .term{{fill:#152149}} text{{font-size:14px;text-anchor:middle;fill:#151e39}}
.term+text{{fill:white;font-weight:600}} .edge{{fill:none;stroke:#586680;stroke-width:1.6}} .arrow{{fill:#586680}}
.small{{font-size:12px;fill:#586680}} code{{background:#eef1ff;padding:.1rem .3rem;border-radius:4px}} li{{margin:.2rem 0}}
@media (prefers-color-scheme:dark){{body{{background:#0d1634;color:#e8ecf8}} svg{{background:#152149;border-color:#243465}}
text{{fill:#e8ecf8}} .node{{fill:#243465;stroke:#9aa6f5}} .term{{fill:#e8ecf8}} .term+text{{fill:#152149}}
.edge{{stroke:#9aa6f5}} .arrow{{fill:#9aa6f5}} .small{{fill:#b8c2e0}} code{{background:#243465}}}}
</style>
<h1>GrantPilot agent graph (LangGraph)</h1>
<p>Generated by <code>python eval/export_graph.py</code> from <code>agent.build_graph()</code>, the graph compiled for every
question. Dashed edges are conditional (<code>tools_condition</code>). Offline: no script or external resource.</p>
{svg}
<h2>MCP tools bound to the model node</h2><ul>{tools}</ul>
<h2>Mermaid (from <code>get_graph().draw_mermaid()</code>)</h2><pre>{mermaid}</pre>
</html>"""


def main() -> None:
    graph, tools = asyncio.run(real_graph())
    mermaid = graph.draw_mermaid()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "agent_graph.mmd").write_text(mermaid, encoding="utf-8")
    (OUT / "agent_graph.md").write_text(
        "# GrantPilot agent graph\n\nGenerated by `python eval/export_graph.py` from `agent.build_graph()`.\n"
        "Offline view: [agent_graph.html](agent_graph.html).\n\n```mermaid\n" + mermaid + "```\n\nMCP tools: "
        + ", ".join(f"`{t}`" for t in tools) + ".\n", encoding="utf-8")
    (OUT / "agent_graph.html").write_text(PAGE.format(
        svg=svg(graph), tools="".join(f"<li><code>{html.escape(t)}</code></li>" for t in tools),
        mermaid=html.escape(mermaid)), encoding="utf-8")
    print(f"nodes: {list(graph.nodes)}")
    print("edges:", [(e.source, e.target, "conditional" if e.conditional else "direct") for e in graph.edges])
    print("tools:", tools)


if __name__ == "__main__":
    main()

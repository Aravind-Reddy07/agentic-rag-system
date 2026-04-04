#!/usr/bin/env python3
"""
Render LangGraph / LangChain runnable graphs into images.

Usage:
  cd /home/aravindreddy07/agentic-rag-system
  python3 scripts/render_langgraph.py

Outputs:
  outputs/graphs/rag_pipeline.png
  outputs/graphs/rag_pipeline_detailed.png  (from outputs/graphs/finbot_rag_pipeline.mmd)

Also maintained by hand (large text, zoom):
  outputs/graphs/pipeline_diagram.html  — open in a browser for readable diagram
  outputs/graphs/finbot_rag_pipeline.mmd — Mermaid source for README / exports
"""

from __future__ import annotations

from pathlib import Path
import sys


def _render_png_or_fallback(runnable, *, name: str, out_dir: Path) -> None:
    png_path = out_dir / f"{name}.png"

    out_dir.mkdir(parents=True, exist_ok=True)

    # Render PNG (uses Mermaid server/API by default).
    try:
        # LangGraph's compiled graphs usually don't expose draw_mermaid_png directly.
        # In LangGraph, the notebook display uses `self.get_graph().draw_mermaid_png()`.
        if hasattr(runnable, "draw_mermaid_png"):
            runnable.draw_mermaid_png(output_file_path=str(png_path))
        elif hasattr(runnable, "get_graph"):
            runnable.get_graph().draw_mermaid_png(output_file_path=str(png_path))
        else:
            raise AttributeError("No draw method available on runnable")
        print(f"[ok] wrote {png_path}")
    except Exception as e:
        raise RuntimeError(f"Failed to render {name} as PNG: {e}") from e


def main() -> None:
    # Ensure `backend.*` imports work when running `python3 scripts/...` from repo root.
    repo_root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(repo_root))

    # Compiled LangGraph pipeline (router -> retrieve/SQL/web/tool -> grading -> generate).
    try:
        from backend.graph.workflow import rag_app
    except ModuleNotFoundError as e:
        if "langgraph" in str(e):
            raise SystemExit(
                "Missing dependency `langgraph`.\n\n"
                "Run this using your project venv python, e.g.:\n"
                "  source venv/bin/activate\n"
                "  python3 scripts/render_langgraph.py\n"
                "or:\n"
                "  ./venv/bin/python3 scripts/render_langgraph.py"
            ) from e
        raise

    out_dir = Path(__file__).resolve().parent.parent / "outputs" / "graphs"

    _render_png_or_fallback(rag_app, name="rag_pipeline", out_dir=out_dir)
    _render_detailed_decision_graph(out_dir=out_dir)


def _render_detailed_decision_graph(*, out_dir: Path) -> None:
    """Render the hand-authored Mermaid (large labels, matches workflow.py).

    For best readability, open ``outputs/graphs/pipeline_diagram.html`` in a browser
    (22px fonts, zoom). PNG export via mermaid.ink may still look small — prefer HTML/PDF.
    """
    from langchain_core.runnables.graph_mermaid import draw_mermaid_png

    repo_root = Path(__file__).resolve().parent.parent
    mmd_path = repo_root / "outputs" / "graphs" / "finbot_rag_pipeline.mmd"
    if not mmd_path.is_file():
        raise FileNotFoundError(
            f"Missing {mmd_path}. Restore finbot_rag_pipeline.mmd from the repo."
        )
    mermaid = mmd_path.read_text(encoding="utf-8")
    # Strip human-only %% comment lines; keep %%{init: ...}%% directives.
    lines = []
    for line in mermaid.splitlines():
        s = line.strip()
        if s.startswith("%%") and not s.startswith("%%{"):
            continue
        lines.append(line)
    mermaid_clean = "\n".join(lines).strip()

    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "rag_pipeline_detailed.png"
    draw_mermaid_png(
        mermaid_syntax=mermaid_clean,
        output_file_path=str(out),
        max_retries=5,
        retry_delay=2.0,
    )
    print(f"[ok] wrote {out} (source: {mmd_path})")


if __name__ == "__main__":
    main()


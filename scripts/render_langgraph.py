#!/usr/bin/env python3
"""
Render LangGraph / LangChain runnable graphs into images.

Usage:
  cd /home/aravindreddy07/agentic-rag-system
  python3 scripts/render_langgraph.py

Outputs:
  outputs/graphs/rag_pipeline.png
  outputs/graphs/rag_pipeline.mmd  (Mermaid source; written if PNG fails)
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
    """Render a clearer decision graph (explicit grading decisions).

    The default LangGraph-rendered image is accurate but hides branch logic inside
    `check_generation_quality()`. This explicit Mermaid diagram shows:
    - retrieval grading decision
    - hallucination grounded decision
    - answer usefulness decision
    - retry cap behavior
    """
    from langchain_core.runnables.graph_mermaid import draw_mermaid_png

    mermaid = """
flowchart LR
  A([User question]) --> B{Router}
  B -->|sql_query| C[SQL Query Node]
  B -->|financial_tool| D[Financial Tool Node]
  B -->|vectorstore| E[Retrieve from Pinecone]
  B -->|web_search| F[Web Search Node]

  E -.->|relevance check| G{Docs relevant retrieval_grader}
  G -.->|yes| H[Generate Answer]
  G -.->|no| F
  F --> H

  H -.->|hallucination check| I{Grounded in docs hallucination_grader}
  I -.->|no: not supported| H
  I -.->|yes| J{Answers question answer_grader}
  J -.->|yes: useful| K([END])
  J -.->|no: not useful| F

  H -.->|retry check| L{Retry count reached limit}
  L -.->|yes| K
  L -.->|no| I

  C --> K
  D --> K
"""
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "rag_pipeline_detailed.png"
    draw_mermaid_png(
        mermaid_syntax=mermaid,
        output_file_path=str(out),
        max_retries=5,
        retry_delay=2.0,
    )
    print(f"[ok] wrote {out}")


if __name__ == "__main__":
    main()


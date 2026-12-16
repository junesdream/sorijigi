"""The variant flags shared by retrieval_eval.py and run_cases.py (the same names as the
settings RERANK, REWRITE, CHUNKING; a flag overrides the setting for this run only)."""

import argparse

from music_rights_agent.config import Settings
from music_rights_agent.rag.constants import RERANKERS


def add_variant_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--rerank", choices=["off", "cross"], help="overrides RERANK")
    parser.add_argument(
        "--rerank-model", choices=sorted(RERANKERS), help="overrides RERANK_MODEL (with --rerank)"
    )
    parser.add_argument("--rewrite", choices=["off", "llm"], help="overrides REWRITE")
    parser.add_argument(
        "--chunking", choices=["section", "overlap", "heading", "semantic"],
        help="overrides CHUNKING (its own Chroma collection)",
    )


def apply_variant(settings: Settings, args: argparse.Namespace) -> None:
    """Set the variant before the first search (assignment is enough: they are read per call)."""
    for name in ("rerank", "rerank_model", "rewrite", "chunking"):
        value = getattr(args, name, None)
        if value:
            setattr(settings, name, value)


def is_baseline(settings: Settings) -> bool:
    return (settings.rerank, settings.rewrite, settings.chunking) == ("off", "off", "section")
    # rerank_model does not matter while rerank is off

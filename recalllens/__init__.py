"""RecallLens — photo-to-cited product recall verdicts on Nebius Token Factory.

Pipeline: image -> vision extraction (nvidia/Nemotron-3.5-Super-VL on Nebius
Token Factory) -> live web recall search (Tavily) -> LLM evidence verification
(Token Factory) -> deterministic citation/verdict guard -> report.
"""

__version__ = "0.1.0"

__all__ = ["__version__"]

"""Generation + vetting pipeline for the codigo-magnus study vault.

Engine-agnostic: the same generation logic runs against a local Ollama server,
any OpenAI-compatible API, or (via the Colab notebook) a T4-hosted model. Output
is always UNVETTED Markdown written to study/<subject>/_inbox/.
"""

__version__ = "0.1.0"

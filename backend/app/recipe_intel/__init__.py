"""Recipe intelligence: deterministic retrieval first, optional local LLM second.

retrieval.py    filters and ranks stored recipes by pantry overlap (no AI, always works)
llm_adapter.py  asks a local Ollama model for a one-line reason per recipe (optional)

The model never picks or invents recipes. It only writes short explanations for
recipes the backend already chose, and anything it returns is validated.
"""

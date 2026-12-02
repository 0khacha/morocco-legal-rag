"""Structure-aware chunking: one chunk per article and language, long articles by alinéa.

``split`` packs paragraphs to a word budget; ``build`` makes the chunks, their IDs,
``embed_text`` headers, metadata and the chunking report. See ``docs/DATA.md``.
"""

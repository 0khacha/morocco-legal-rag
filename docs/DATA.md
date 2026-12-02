# Data

## Source policy

- Only official sources: the Secrétariat Général du Gouvernement / Bulletin Officiel,
  the Ministry of Justice portal, and the official sites of the relevant ministries.
  The code enforces this through `OFFICIAL_DOMAIN_SUFFIXES` in `schemas.py`.
- The Arabic text is authoritative. French versions are translations.
- Prefer consolidated versions. When none exists, record the amending texts and flag it.
- Raw files live in `data/raw/` and are never committed. `data/manifest.yaml` records
  where each one came from, when it was downloaded, and its SHA-256.

## Manifest entry (`ManifestEntry`)

| Field | Type | Notes |
|---|---|---|
| `law_id` | kebab-case str | Shared by the AR and FR versions of the same law |
| `title_fr`, `title_ar` | str or null | At least one is required |
| `law_number` | str or `TODO:verify` | |
| `language` | `ar` or `fr` | |
| `file` | str | Relative to `data/raw/`, forward slashes |
| `source_url` | URL or `TODO:verify` | Official domain only |
| `downloaded_at` | date | |
| `publication_date` | date or `TODO:verify` | |
| `bo_number` | str or `TODO:verify` | Bulletin Officiel number |
| `amending_texts` | list of str | |
| `status` | `in_force`, `amended` or `repealed` | |
| `consolidated` | bool | |
| `sha256` | 64 hex chars | Checksum of the raw file |

## Chunk metadata (`ChunkMetadata`)

`law_id, law_title_fr, law_title_ar, law_number, article_number, hierarchy_path, language,
version_date, bo_number, status, source_url, page`.

One article per chunk. Long articles are split by alinéa, and each part keeps its parent
headers in `hierarchy_path`.

## Corpus

| Law | Status in corpus |
|---|---|
| Constitution (2011) | not yet ingested |
| Code de la famille | not yet ingested |
| Code du travail | phase 2 |
| Dahir des Obligations et Contrats | not yet ingested |
| Protection des données personnelles | not yet ingested |

Law numbers and references go into the manifest only after they are checked against the
official source.

# Facts to verify

Every value written as `TODO:verify` anywhere in the repository must be listed here,
with what needs checking and where to check it. Values copied as printed from a source
document, but not yet checked against the Bulletin Officiel (BO), are listed too and
marked `TODO:verify`. Remove a row once the value is confirmed against an official source,
and record that source in the manifest.

"AR p. N" / "FR p. N" are PDF pages of `data/raw/code-du-travail/ar.pdf` / `fr.pdf`.

## Code du travail (`code-du-travail`)

### Publication of the law

| Location | Field | Status | What to verify | Where to check |
|---|---|---|---|---|
| manifest, AR entry | `publication_date`, `bo_number` | TODO:verify | AR p. 3 footnote: BO (Arabic edition) no. 5167 of 8 Dec 2003, p. 3969 | BO archive, sgg.gov.ma |
| manifest, FR entry | `publication_date`, `bo_number` | TODO:verify | FR p. 2 footnote: BO (French edition) no. 5210 of 6 May 2004, p. 600 | BO archive, sgg.gov.ma |

### Amending laws (manifest `amending_texts`, values as printed)

| Law number | Status | As printed | What to verify |
|---|---|---|---|
| 032.26 | TODO:verify | AR p. 2: dahir 1.26.27 of 17 Moharram 1448 (3 Jul 2026), BO 7526 of 16 Jul 2026, p. 4422 | Unusual format (three digits before the dot): confirm the law number, the dahir, and which articles it amends (only art. 193 carries a footnote) |
| 02.21 | TODO:verify | AR p. 2: dahir 1.21.01 of 22 Joumada II 1442 (5 Feb 2021), BO 6959 bis of 9 Feb 2021, p. 1139; amends arts. 32 and 256 | Number, dahir, BO reference |
| 19.12 | TODO:verify | AR p. 2: dahir 1.16.21 of 6 Kaada 1437 (10 Aug 2016), BO 6493 of 22 Aug 2016, p. 6175 | The dahir is printed 1.16.21, but other adala.justice.gov.ma documents give 1.16.121. Also confirm which articles use the substituted term "العاملات أو العمال المنزليين" |
| 11.58 / 58.11 | TODO:verify | AR p. 2 prints 11.58; FR p. 2 prints 58.11 (Cour de cassation); dahir 1.11.170, BO 5989 bis of 26 Oct 2011, p. 5228 | Which number is right (the French cover suggests 58.11) |
| 48.06 | TODO:verify | AR p. 2: dahir 1.06.233, BO 5519 of 23 Apr 2007, p. 1283. FR p. 2: BO (French edition) 5522 of 3 May 2007, p. 581 | Number, dahir, both BO references |

### Version of the French text

| Location | Field | Status | What to verify | Where to check |
|---|---|---|---|---|
| manifest, FR entry | `version_date` | TODO:verify | The newest official French consolidation found is dated 26 Oct 2011 (FR p. 1). Look for a newer one | adala.justice.gov.ma, sgg.gov.ma |
| `articles.jsonl` | `fr_version_mismatch` | TODO:verify | Detection relies on the Arabic footnotes (see `docs/DATA.md`). An amendment the Arabic PDF does not footnote is not detected. Check the list of flagged articles (currently 4, 32, 193, 256) against the amending laws above | The amending laws in the BO |

## Law 09-08 (`loi-09-08`) and decree 2-09-165 (`decret-2-09-165`)

"AR/FR p. N" are PDF pages of `data/raw/loi-09-08/ar.pdf` / `fr.pdf` and
`data/raw/decret-2-09-165/ar.pdf`.

| Location | Field | Status | What to verify | Where to check |
|---|---|---|---|---|
| manifest, `loi-09-08` AR | `publication_date`, `bo_number` | TODO:verify | AR footnote: BO (Arabic edition) no. 5711 of 27 Safar 1430 (23 Feb 2009), p. 552 | BO archive, sgg.gov.ma |
| manifest, `loi-09-08` FR | `publication_date`, `bo_number` | TODO:verify | FR footnote: BO (French edition) no. 5714 of 7 Rabii I 1430 (5 Mar 2009), p. 345 | BO archive, sgg.gov.ma |
| manifest, `loi-09-08` | `consolidated`, amendments | TODO:verify | Recorded as not consolidated; amendments since 2009 not checked (AR art. 32 note: "رئيس الحكومة" replaces "الوزير الأول" under the 2011 Constitution) | sgg.gov.ma, adala.justice.gov.ma |
| manifest, `decret-2-09-165` AR | `publication_date`, `bo_number` | TODO:verify | AR p. 1 footnote: BO no. 5744 of 24 Joumada II 1430 (18 Jun 2009), p. 3571 | BO archive, sgg.gov.ma |
| manifest, `decret-2-09-165` | French version | TODO:verify | No French text found on an official host (adala, Dec 2026); French questions get the Arabic text with a note that no French version is indexed | BO French edition of June 2009, sgg.gov.ma |

## Code de la famille (`code-de-la-famille`)

"AR/FR p. N" are PDF pages of `data/raw/code-de-la-famille/ar.pdf` / `fr.pdf`.

| Location | Field | Status | What to verify | Where to check |
|---|---|---|---|---|
| manifest, AR entry | `publication_date`, `bo_number` | TODO:verify | AR footnote: BO (Arabic edition) no. 5184 of 14 Dou al Hijja 1424 (5 Feb 2004), p. 418 | BO archive, sgg.gov.ma |
| manifest, FR entry | `publication_date`, `bo_number` | TODO:verify | FR footnote: BO (French edition) no. 5358 of 2 Ramadan 1426 (6 Oct 2005), p. 667 | BO archive, sgg.gov.ma |
| manifest, `amending_texts` | all values | TODO:verify | As printed on AR p. 1 (65.21: dahir 1.21.73, BO 7008 of 29 Jul 2021, p. 5774; 102.15: dahir 1.16.2, BO 6433 of 25 Jan 2016, p. 420; 08.09: dahir 1.10.103, BO 5859 of 26 Jul 2010, p. 3837) and FR p. 1 (102.15: BO 6436 of 4 Feb 2016, p. 163; 08.09: BO 5862 of 5 Aug 2010, p. 1522) | BO archive, sgg.gov.ma |

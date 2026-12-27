# STATUS — ged-tools
_Updated 2026-12-01_

Python GEDCOM tools (see README). Last work: `source_unit` (parish / cemetery place) on Matricula + Geneanet records (24. 10.), `narrative_to_gedcom` (Slovenian narrative PDF → GEDCOM), Geneanet cemeteries per contributor, name placeholders (8.–11. 9.).

**Next**
- [ ] Sort out `.todo/` — old scratch scripts (publish.sh, webtrees-update.sh, extract-surnames.py …): move keepers into `tools/`, delete the rest
- [ ] `.env` stays out of git (check `.gitignore`)
- [ ] Re-clean + rebuild index JSON for all trees so `name_lower` per-word re-casing applies (≈90 trees change, e.g. Munda `Terezija /KRAMBERGER/`)
- [ ] `name_placeholder` misses "NI PODATKA" (no data) as a given name
- [ ] Rebuild index JSON for trees cleaned after 8. 9. (Ivanc, Košir, Mali, Renko, Lutman …) so placeholder-only families drop out (`--mode full` or `--force`)

**Decided**
- `gedcom_to_json` fetches Matricula book pages (link type) one at a time across all workers, 1 s apart; a 403/429 is never retried and 3 in a row stop fetching for the run (unresolved links stay on their event, next run asks again). `.gedcom_to_json.cache` is saved every 25 new books and on abort, and is portable between machines (plain JSON keyed by book URL)
- Source GEDCOMs (SIstory WW2 victims, `data/sistory/`) bypass `gedcom_cleaner` and go through `gedcom_to_json --input-dir data/sistory --persons-only`: persons only, parents kept in `parents_list` without id, file stem used as written (`SIstory-WW2-military`)
- `gedcom_query --eka` / `--y-dna` / `--mt-dna` (whole line): walks HUSB (Y-DNA) / WIFE (mtDNA) through FAMC, skipping PEDI adopted/foster/sealing/step; start = named `--person`s, else home person (_STP); no birth date → CHR date shown as `bapt. …`; `--last-surname` stops at the earliest line ancestor with a real surname (`_is_name_placeholder` from the cleaner), else plain EKA
- `gedcom_to_json` drops families where every spouse and child is a placeholder (`<private>`, bare NN, missing), the marriage is empty/`<private>` and there are no links. `fam_partner_private` keeps such FAMs redacted for webtrees (since cf400ef), which bloated the index (Kovačič 40 405 → 24 234 families)
- `gedcom_to_json` passes DATE values through verbatim; `extract_year` (partner order, estimated birth year) prefers a 4-digit year, takes a 3-digit year only as a whole token, B.C. → negative, non-Gregorian/Julian calendars → None. Output sort stays on the raw date text
- `dd_mmm_yyyy` returns values that already match the GEDCOM date grammar unchanged (ABT/EST/CAL/BEF/AFT, BET…AND, FROM/TO, INT (text), dual years, B.C./BCE, @#D…@ calendars); heuristics only run on everything else
- `source_unit` comes from the converters: Matricula = the parish of the row's book as `matricula-index.json` names it (else the row's župnija), Geneanet = cemetery place minus postcode (else the cemetery name)
- `name_lower` re-cases ALL-CAPS *words* (2+ letters, no lowercase), not only all-caps values, so `Given /SURNAME/` exports are fixed; mixed-case words, single letters, parenthesized text and Roman numerals outside the surname (`III`, `II.,`) stay verbatim
- Slovenian sorting (file lists, contributors, surnames) goes through `tools/collation.sort_key` (PyICU, `sl_SI`), never `locale.strxfrm` — the C-library sl_SI collation differs between macOS and Linux
- Run all scripts from the repo root; `data/` is an external symlink (`~/Work/srd/srd-indeks`)
- UTF-8 file with stray cp1250 bytes (BOM, or mostly-valid UTF-8): decode as UTF-8, cp1250 only for the invalid byte runs (`_decode_mostly_utf8`) — never the whole file as cp1250

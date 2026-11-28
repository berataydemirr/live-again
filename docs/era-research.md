# Period & Geography Research Architecture (Issue #4)

## Multi-Source Strategy

1. **Wikipedia (`tr` + `en`)** (`app/integrations/web/wikipedia.py`)
   - Baseline encyclopedic context for city, district, and decade queries.
2. **Wikimedia Commons** (`app/integrations/web/period_sources.py`)
   - Queries `commons.wikimedia.org/w/api.php` (`generator=search`, `gsrnamespace=6`).
   - Strictly filters to open licenses (`CC0`, `Public Domain`, `PD`, `CC BY`, `CC-BY`) so historical photographs can safely serve as period atmosphere visual references.
3. **SALT Araştırma & İstanbul Ansiklopedisi** (`archival_references`)
   - Surfaces curated archival search pointers (`archives.saltresearch.org`).
   - Copyrighted/restricted archival scans are **not** passed directly as image-model visual references without explicit rights clearance; they serve as textual/research context.
4. **Curated Decade × City Glossary** (`app/pipeline/era_glossary.py`)
   - Covers `1950`, `1960`, `1970`, `1980`, `1990` across `İstanbul` (including Taksim, Kadıköy/Moda), `Ankara` (including Kızılay), `İzmir` (including Kordon), and `Anadolu` (Anatolian towns).
   - Provides period vehicles, clothing, architecture, film stock, and `not_yet_built` landmark exclusions (e.g., pre-1969 Taksim has no AKM glass facade; pre-1973 Istanbul has no Bosphorus Bridge).
5. **Relative Time & District Sanitization** (`app/pipeline/era.py`)
   - Resolves Turkish relative expressions (e.g., *"askerden döndükten sonra"*, *"kızım doğmadan"*) with the person's `birth_year` into absolute years.
   - Strips street/building/door details from `place` to enforce district/city-only granularity.
   - Generates per-era negative prompts (`era_negatives`).
6. **Vision Anachronism Gate** (`app/pipeline/anachronism.py`)
   - Inspects generated images via `llm.look` (*"What in this scene does not belong to this era/place?"*) and triggers at most 1 targeted `REFINE` pass (`google/nano-banana-2.1/edit`) if an anachronism is found.


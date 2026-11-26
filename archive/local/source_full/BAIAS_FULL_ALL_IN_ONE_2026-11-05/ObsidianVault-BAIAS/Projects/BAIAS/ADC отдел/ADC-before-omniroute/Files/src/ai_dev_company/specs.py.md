---
project: "ADC-before-omniroute"
file: "src/ai_dev_company/specs.py"
lang: "python"
size: 1714
lines: 41
mtime: "2026-10-26T10:01:08.000Z"
sha256: 737c1e2814231414
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# src/ai_dev_company/specs.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `src/ai_dev_company/specs.py`

```python
"""Specification ingestion with explicit failure for unsupported/scanned documents."""
from pathlib import Path


class SpecExtractionError(ValueError):
    """Raised when a specification cannot be extracted safely/usefully."""


def extract_spec_text(path: Path) -> str:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".rst"}:
        text = path.read_text(encoding="utf-8", errors="replace")
    elif suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise SpecExtractionError("PDF support is not installed. Install with: pip install -e '.[pdf]'") from exc
        try:
            reader = PdfReader(str(path))
            if reader.is_encrypted:
                raise SpecExtractionError("The PDF is encrypted; provide an unlocked copy.")
            text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
        except SpecExtractionError:
            raise
        except Exception as exc:
            raise SpecExtractionError(f"Could not read PDF: {exc}") from exc
        if len(text.strip()) < 80:
            raise SpecExtractionError(
                "Very little text was extracted from this PDF. It may be scanned/image-only; "
                "OCR is not configured, so provide a text-based PDF or .txt/.md file."
            )
    else:
        raise SpecExtractionError(f"Unsupported specification format: {suffix or '(no extension)'}. Use PDF, TXT, MD, or RST.")
    text = text.strip()
    if not text:
        raise SpecExtractionError("Specification is empty after text extraction.")
    return text
```

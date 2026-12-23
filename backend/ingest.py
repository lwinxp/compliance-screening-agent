from __future__ import annotations

import csv
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, field_validator

logger = logging.getLogger(__name__)

KNOWN_COUNTRY_ALIASES = {
    "russia": "RUS", "russian federation": "RUS", "ru": "RUS",
    "china": "CHN", "cn": "CHN", "prc": "CHN",
    "germany": "DEU", "de": "DEU",
    "japan": "JPN", "jp": "JPN",
    "united states": "USA", "us": "USA", "united states of america": "USA",
    "united kingdom": "GBR", "uk": "GBR", "gb": "GBR",
    "france": "FRA", "fr": "FRA",
    "south korea": "KOR", "korea": "KOR", "kr": "KOR",
    "iran": "IRN", "ir": "IRN",
    "north korea": "PRK", "dprk": "PRK", "kp": "PRK",
    "cuba": "CUB", "cu": "CUB",
    "syria": "SYR", "sy": "SYR",
    "myanmar": "MMR", "burma": "MMR", "mm": "MMR",
    "belarus": "BLR", "by": "BLR",
    "venezuela": "VEN", "ve": "VEN",
    "india": "IND", "in": "IND",
    "brazil": "BRA", "br": "BRA",
    "canada": "CAN", "ca": "CAN",
    "australia": "AUS", "au": "AUS",
    "sweden": "SWE", "se": "SWE",
    "netherlands": "NLD", "nl": "NLD",
    "spain": "ESP", "es": "ESP",
    "mexico": "MEX", "mx": "MEX",
    "singapore": "SGP", "sg": "SGP",
}


def normalize_country(raw: str) -> str:
    stripped = raw.strip()
    if len(stripped) == 3 and stripped.isalpha():
        return stripped.upper()
    lookup = KNOWN_COUNTRY_ALIASES.get(stripped.lower())
    if lookup:
        return lookup
    return stripped.upper()[:3]


class EntityRow(BaseModel):
    name: str
    address: str
    country: str

    @field_validator("name", "address", "country")
    @classmethod
    def sanitize(cls, v: str) -> str:
        v = str(v).strip()
        if len(v) > 500:
            raise ValueError("Field exceeds 500 character limit")
        v = v.replace("\x00", "")
        v = "".join(ch for ch in v if ch == "\n" or ch == "\t" or (ord(ch) >= 32))
        if v and v[0] in ("=", "+", "-", "@"):  # [ADR-7.2] CSV formula injection prevention
            v = "'" + v
        return v


@dataclass
class ValidationWarning:
    row: int
    field: str
    message: str


@dataclass
class IngestResult:
    entities: List[EntityRow] = field(default_factory=list)
    warnings: List[ValidationWarning] = field(default_factory=list)
    skipped_rows: int = 0
    duplicate_count: int = 0
    country_normalized_count: int = 0

    @property
    def is_empty(self) -> bool:
        return len(self.entities) == 0


# [ADR-2.4] Comprehensive file validation — normalize, deduplicate, sanitize
def _parse_rows(
    raw_rows: list[dict[str, str]],
    source: str = "file",
) -> IngestResult:
    result = IngestResult()
    seen_keys: set[str] = set()

    for i, row in enumerate(raw_rows):
        row_num = i + 2
        name = str(row.get("name", "") or "").strip()
        address = str(row.get("address", "") or "").strip()
        country_raw = str(row.get("country", "") or "").strip()

        if not name:
            result.warnings.append(ValidationWarning(row_num, "name", "Empty name — row skipped"))
            result.skipped_rows += 1
            continue

        if not country_raw:
            result.warnings.append(ValidationWarning(row_num, "country", f"Empty country for '{name}' — row skipped"))
            result.skipped_rows += 1
            continue

        country = normalize_country(country_raw)
        if country != country_raw.strip():
            result.warnings.append(ValidationWarning(row_num, "country", f"'{country_raw}' normalized to '{country}'"))
            result.country_normalized_count += 1

        if len(name) > 500:
            result.warnings.append(ValidationWarning(row_num, "name", f"Name too long ({len(name)} chars) — truncated"))
            name = name[:500]

        if len(address) > 500:
            result.warnings.append(ValidationWarning(row_num, "address", f"Address too long ({len(address)} chars) — truncated"))
            address = address[:500]

        dedup_key = f"{name.lower()}|{address.lower()}|{country}"
        if dedup_key in seen_keys:
            result.warnings.append(ValidationWarning(row_num, "name", f"Duplicate of '{name}' — skipped"))
            result.duplicate_count += 1
            continue
        seen_keys.add(dedup_key)

        try:
            entity = EntityRow(name=name, address=address, country=country)
            result.entities.append(entity)
        except Exception as e:
            result.warnings.append(ValidationWarning(row_num, "row", f"Validation failed: {e}"))
            result.skipped_rows += 1

    return result


def load_csv(path: Path) -> IngestResult:
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames is None:
                return IngestResult(warnings=[ValidationWarning(0, "file", "Could not read CSV headers")])

            headers = [h.lower().strip() for h in reader.fieldnames]
            missing = {"name", "address", "country"} - set(headers)
            if missing:
                return IngestResult(
                    warnings=[ValidationWarning(0, "file", f"Missing required columns: {', '.join(sorted(missing))}")]
                )

            normalized_rows = []
            for row in reader:
                normalized = {k.lower().strip(): v for k, v in row.items()}
                normalized_rows.append(normalized)

            if not normalized_rows:
                return IngestResult(warnings=[ValidationWarning(0, "file", "File has headers but no data rows")])

            if len(normalized_rows) > 200:
                return IngestResult(
                    warnings=[ValidationWarning(0, "file", f"Too many rows ({len(normalized_rows)}); max 200")]
                )

            return _parse_rows(normalized_rows, str(path))

    except UnicodeDecodeError:
        return IngestResult(warnings=[ValidationWarning(0, "file", "File encoding error — expected UTF-8")])
    except Exception as e:
        return IngestResult(warnings=[ValidationWarning(0, "file", f"Failed to read CSV: {e}")])


# [ADR-2.4b] XLSX uses first sheet by default (PoC assumption)
def load_xlsx(path: Path, sheet_name: str | None = None) -> IngestResult:
    try:
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True)

        if not wb.sheetnames:
            wb.close()
            return IngestResult(warnings=[ValidationWarning(0, "file", "Workbook has no sheets")])

        target = sheet_name if sheet_name and sheet_name in wb.sheetnames else wb.sheetnames[0]
        if sheet_name and sheet_name not in wb.sheetnames:
            logger.info("Sheet '%s' not found, using first sheet '%s'", sheet_name, target)

        ws = wb[target]
        headers: Optional[list[str]] = None
        raw_rows: list[dict[str, str]] = []

        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i == 0:
                headers = [str(h).lower().strip() for h in row if h is not None]
                missing = {"name", "address", "country"} - set(headers)
                if missing:
                    wb.close()
                    return IngestResult(
                        warnings=[ValidationWarning(0, "file", f"Missing required columns: {', '.join(sorted(missing))}")]
                    )
                continue
            if headers is None:
                break
            row_dict = {}
            for j, val in enumerate(row):
                if j < len(headers):
                    row_dict[headers[j]] = str(val) if val is not None else ""
            raw_rows.append(row_dict)

        wb.close()

        if not raw_rows:
            return IngestResult(warnings=[ValidationWarning(0, "file", "File has headers but no data rows")])

        if len(raw_rows) > 200:
            return IngestResult(
                warnings=[ValidationWarning(0, "file", f"Too many rows ({len(raw_rows)}); max 200")]
            )

        return _parse_rows(raw_rows, str(path))

    except Exception as e:
        return IngestResult(warnings=[ValidationWarning(0, "file", f"Failed to read XLSX: {e}")])


def load_file(path: Path, sheet_name: str | None = None) -> IngestResult:
    if path.suffix == ".csv":
        return load_csv(path)
    if path.suffix == ".xlsx":
        return load_xlsx(path, sheet_name)
    return IngestResult(warnings=[ValidationWarning(0, "file", f"Unsupported file type: {path.suffix}. Use .csv or .xlsx")])

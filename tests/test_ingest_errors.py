from __future__ import annotations

from pathlib import Path

import pytest
from backend.ingest import load_csv, load_file, load_xlsx, normalize_country, IngestResult

FIXTURES = Path(__file__).parent / "fixtures"


def test_valid_minimal():
    result = load_csv(FIXTURES / "valid_minimal.csv")
    assert len(result.entities) == 2
    assert result.skipped_rows == 0
    assert result.warnings == []


def test_missing_columns():
    result = load_csv(FIXTURES / "missing_columns.csv")
    assert result.is_empty
    assert any("Missing required columns" in w.message for w in result.warnings)
    assert any("country" in w.message for w in result.warnings)


def test_empty_fields_skipped():
    result = load_csv(FIXTURES / "empty_fields.csv")
    assert len(result.entities) == 2
    assert result.entities[0].name == "Lukoil"
    assert result.entities[1].name == "Rosneft"
    assert result.skipped_rows == 2
    assert any("Empty name" in w.message for w in result.warnings)


def test_wrong_country_normalized():
    result = load_csv(FIXTURES / "wrong_country_format.csv")
    countries = {e.country for e in result.entities}
    assert "RUS" in countries
    assert "CHN" in countries
    assert "DEU" in countries
    assert "JPN" in countries
    assert "KOR" in countries
    assert result.country_normalized_count > 0
    assert any("normalized" in w.message.lower() for w in result.warnings)


def test_special_characters_handled():
    result = load_csv(FIXTURES / "special_characters.csv")
    assert len(result.entities) >= 5
    names = [e.name for e in result.entities]
    assert any("Müller" in n for n in names)
    assert any("Société" in n for n in names)
    assert any("日本" in n for n in names)
    sql_injection = [e for e in result.entities if "DROP TABLE" in e.name]
    assert len(sql_injection) == 1


def test_mixed_case_headers():
    result = load_csv(FIXTURES / "mixed_case_headers.csv")
    assert len(result.entities) == 2
    assert result.entities[0].name == "Lukoil"


def test_extra_columns_ignored():
    result = load_csv(FIXTURES / "extra_columns.csv")
    assert len(result.entities) == 2
    assert result.warnings == []


def test_duplicates_deduplicated():
    result = load_csv(FIXTURES / "duplicates.csv")
    assert len(result.entities) == 3
    assert result.duplicate_count == 1
    assert any("Duplicate" in w.message for w in result.warnings)


def test_only_headers_empty():
    result = load_csv(FIXTURES / "only_headers.csv")
    assert result.is_empty
    assert any("no data rows" in w.message.lower() for w in result.warnings)


def test_long_values_truncated():
    result = load_csv(FIXTURES / "long_values.csv")
    assert len(result.entities) == 2
    long_entity = [e for e in result.entities if len(e.name) <= 500]
    assert len(long_entity) == 2
    assert any("truncated" in w.message.lower() for w in result.warnings)


def test_unsupported_file_type():
    result = load_file(Path("test.json"))
    assert result.is_empty
    assert any("Unsupported" in w.message for w in result.warnings)


def test_nonexistent_file():
    result = load_csv(Path("/nonexistent/path.csv"))
    assert result.is_empty
    assert any("Failed to read" in w.message for w in result.warnings)


def test_normalize_country_iso3():
    assert normalize_country("RUS") == "RUS"
    assert normalize_country("rus") == "RUS"
    assert normalize_country("USA") == "USA"


def test_normalize_country_full_name():
    assert normalize_country("Russia") == "RUS"
    assert normalize_country("china") == "CHN"
    assert normalize_country("Germany") == "DEU"
    assert normalize_country("United States") == "USA"
    assert normalize_country("United Kingdom") == "GBR"


def test_normalize_country_two_letter():
    assert normalize_country("RU") == "RUS"
    assert normalize_country("CN") == "CHN"
    assert normalize_country("DE") == "DEU"
    assert normalize_country("JP") == "JPN"
    assert normalize_country("KR") == "KOR"


def test_normalize_country_unknown():
    result = normalize_country("XYZ")
    assert result == "XYZ"
    result = normalize_country("Atlantis")
    assert len(result) == 3


def test_sample_entities_csv():
    path = Path("examples/sample_entities.csv")
    if not path.exists():
        pytest.skip("Sample CSV not found")
    result = load_csv(path)
    assert len(result.entities) == 20
    assert result.skipped_rows == 0
    assert result.duplicate_count == 0

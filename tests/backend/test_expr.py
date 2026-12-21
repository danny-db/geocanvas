"""The user-expression boundary: what a user (or the agent) may type into calculate,
test_condition, route_by_conditions and reader filters.

Run: .venv/bin/python -m pytest tests/backend
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app" / "backend"))

from geocanvas.compiler.expr import MAX_EXPRESSION_LENGTH, ExpressionError, validate_expression  # noqa: E402
from geocanvas.compiler.sql import Column, Geometry, Ident, Rel, Schema  # noqa: E402

REL = Rel(Ident.of("crashes__out"), Schema((Column("severity"), Column("LGA_NAME"), Column("fatalities"), Column("geom", Geometry(4326)),
                                           Column("accident_date", "date"), Column("tags", "array<string>"))))


# sqlglot parses these into its own classes (TS_OR_DS_TO_DATE, PAD, STR_POSITION, ...). They are listed functions,
# and the user guide's examples use some of them, so each must validate and render as the function that was typed.
@pytest.mark.parametrize("text, rendered", [
    ("year(accident_date)", "YEAR(t.`accident_date`)"),
    ("month(accident_date)", "MONTH(t.`accident_date`)"),
    ("day(accident_date)", "DAY(t.`accident_date`)"),
    ("dayofmonth(accident_date)", "DAYOFMONTH(t.`accident_date`)"),
    ("dayofweek(accident_date)", "DAYOFWEEK(t.`accident_date`)"),
    ("dayofyear(accident_date)", "DAYOFYEAR(t.`accident_date`)"),
    ("weekofyear(accident_date)", "WEEKOFYEAR(t.`accident_date`)"),
    ("date_add(accident_date, 7)", "DATE_ADD(t.`accident_date`, 7)"),
    ("date_sub(accident_date, 7)", "DATE_ADD(t.`accident_date`, 7 * -1)"),
    ("date_format(accident_date, 'yyyy-MM')", "DATE_FORMAT(t.`accident_date`, 'yyyy-MM')"),
    ("date_trunc('MONTH', accident_date)", "DATE_TRUNC('MONTH', t.`accident_date`)"),
    ("to_date(severity, 'dd/MM/yyyy')", "TO_DATE(t.`severity`, 'dd/MM/yyyy')"),
    ("startswith(severity, 'Fatal')", "STARTSWITH(t.`severity`, 'Fatal')"),
    ("endswith(severity, 'accident')", "ENDSWITH(t.`severity`, 'accident')"),
    ("instr(severity, 'injury')", "LOCATE('injury', t.`severity`)"),
    ("locate('injury', severity)", "LOCATE('injury', t.`severity`)"),
    ("lpad(lga_name, 20, '.')", "LPAD(t.`LGA_NAME`, 20, '.')"),
    ("rpad(lga_name, 20, '.')", "RPAD(t.`LGA_NAME`, 20, '.')"),
    ("format_string('%s crashes', lga_name)", "FORMAT_STRING('%s crashes', t.`LGA_NAME`)"),
    ("size(tags)", "SIZE(t.`tags`)"),
    ("split(lga_name, ' ')", "SPLIT(t.`LGA_NAME`, ' ')"),
])
def test_functions_sqlglot_renames_are_allowed(text, rendered):
    assert str(validate_expression(text, REL).sql) == f"({rendered})"


@pytest.mark.parametrize("text, rendered", [
    ("severity = 'Fatal accident'", "(t.`severity` = 'Fatal accident')"),
    ("lga_name = 'MELBOURNE'", "(t.`LGA_NAME` = 'MELBOURNE')"),
    ("ST_Area(geom) > 1 AND fatalities >= 1", "(ST_AREA(t.`geom`) > 1 AND t.`fatalities` >= 1)"),
    ("CASE WHEN fatalities > 0 THEN 'fatal' ELSE 'other' END", "(CASE WHEN t.`fatalities` > 0 THEN 'fatal' ELSE 'other' END)"),
    ("lga_name IN ('A', 'B') OR severity IS NULL", "(t.`LGA_NAME` IN ('A', 'B') OR t.`severity` IS NULL)"),
    ("CAST(fatalities AS DOUBLE) / 2", "(CAST(t.`fatalities` AS DOUBLE) / 2)"),
])
def test_allowed_expressions_are_resolved_and_re_rendered(text, rendered):
    assert str(validate_expression(text, REL).sql) == rendered


def test_quotes_are_escaped_with_backslashes():
    # On Databricks two adjacent quotes concatenate rather than escape, so backslashes are required.
    assert "'it\\'s'" in str(validate_expression("lga_name = 'it\\'s'", REL).sql)


@pytest.mark.parametrize("text, code", [
    ("(SELECT 1)", "forbidden_expression"),
    ("severity = 'x'; DROP TABLE y", "forbidden_expression"),
    ("fatalities IN (SELECT 1)", "forbidden_expression"),
    ("count(*)", "forbidden_expression"),
    ("row_number() OVER (ORDER BY fatalities)", "forbidden_expression"),
    ("secret_fn(severity)", "forbidden_expression"),
    ("ai_query('model', severity)", "forbidden_expression"),
    ("read_files('/Volumes/x')", "forbidden_expression"),
    ("t.severity = 'x'", "forbidden_expression"),
    ("sevrity = 'x'", "unknown_attribute"),
    ("severity = ", "bad_expression"),
    ("", "bad_expression"),
])
def test_forbidden_or_bad_expressions_are_rejected(text, code):
    with pytest.raises(ExpressionError) as e:
        validate_expression(text, REL)
    assert e.value.code == code


def test_unknown_attribute_suggests_the_closest_name():
    with pytest.raises(ExpressionError) as e:
        validate_expression("sevrity = 'x'", REL)
    assert "severity" in e.value.suggestions


def test_length_cap():
    with pytest.raises(ExpressionError):
        validate_expression("fatalities + " * (MAX_EXPRESSION_LENGTH // 12) + "1", REL)

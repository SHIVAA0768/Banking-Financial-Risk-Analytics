"""
Workbook loading and validation (Q17).

load_and_validate_workbook() never raises for bad user files - it returns
(data, ValidationResult). If result.ok is False, analysis must not run.
The original workbook is never modified; cleaning is done on in-memory copies.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import pandas as pd
import config


@dataclass
class ValidationResult:
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    record_counts: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors


def _to_numeric(series: pd.Series) -> pd.Series:
    if series.dtype == object:
        cleaned = (series.astype(str)
                   .str.replace(r"(?i)rs\.?|inr|[,\s$\u20b9]", "", regex=True))
        return pd.to_numeric(cleaned, errors="coerce")
    return pd.to_numeric(series, errors="coerce")


def load_and_validate_workbook(file_obj, file_name: str | None = None):
    """Return (data_dict, ValidationResult)."""
    res = ValidationResult()
    name = file_name or getattr(file_obj, "name", "") or ""

    if name and not str(name).lower().endswith((".xlsx", ".xlsm")):
        res.errors.append(f"Wrong file type '{name}'. Please upload an Excel .xlsx workbook.")
        return {}, res

    try:
        xl = pd.ExcelFile(file_obj, engine="openpyxl")
    except Exception as exc:  # corrupt / not an Excel file
        res.errors.append(f"The file could not be read as an Excel workbook "
                          f"({type(exc).__name__}: {exc}).")
        return {}, res

    sheet_map = {s.strip().lower(): s for s in xl.sheet_names}
    missing = [s for s in config.REQUIRED_COLUMNS if s.lower() not in sheet_map]
    if missing:
        res.errors.append(f"Missing required sheet(s): {missing}. "
                          f"Sheets found in the file: {xl.sheet_names}.")
        return {}, res

    data = {}
    for sheet, required in config.REQUIRED_COLUMNS.items():
        try:
            df = xl.parse(sheet_map[sheet.lower()])
        except Exception as exc:
            res.errors.append(f"Sheet '{sheet}' could not be read ({exc}).")
            continue
        df.columns = [str(c).strip() for c in df.columns]
        lower = {c.lower(): c for c in df.columns}
        rename = {lower[c.lower()]: c
                  for c in required + config.OPTIONAL_COLUMNS.get(sheet, [])
                  if c not in df.columns and c.lower() in lower}
        df = df.rename(columns=rename).dropna(how="all")

        if df.empty:
            res.errors.append(f"Sheet '{sheet}' is empty.")
            continue
        absent = [c for c in required if c not in df.columns]
        if absent:
            res.errors.append(f"Sheet '{sheet}' is missing required column(s): {absent}. "
                              f"Columns found: {list(df.columns)}.")
            continue
        data[sheet] = df

    if res.errors:
        return {}, res

    _clean(data, res)
    if res.errors:
        return {}, res
    res.record_counts = {s: len(d) for s, d in data.items()}
    return data, res


def _clean(data: dict, res: ValidationResult) -> None:
    for sheet, df in data.items():
        # optional columns missing -> warning only
        opt_missing = [c for c in config.OPTIONAL_COLUMNS.get(sheet, []) if c not in df.columns]
        if opt_missing:
            res.warnings.append(f"{sheet}: optional column(s) not found {opt_missing}; "
                                f"related analysis will be limited.")

        # trim ID text
        for c in [c for c in df.columns if c.endswith("_ID")]:
            df[c] = df[c].where(df[c].isna(), df[c].astype(str).str.strip())

        # numeric coercion
        for c in config.NUMERIC_COLUMNS.get(sheet, []):
            if c in df.columns:
                before = int(df[c].notna().sum())
                df[c] = _to_numeric(df[c])
                lost = before - int(df[c].notna().sum())
                if lost:
                    res.warnings.append(f"{sheet}.{c}: {lost} value(s) were not numeric and were ignored.")
        # dates
        for c in config.DATE_COLUMNS.get(sheet, []):
            if c in df.columns:
                before = int(df[c].notna().sum())
                df[c] = pd.to_datetime(df[c], errors="coerce")
                lost = before - int(df[c].notna().sum())
                if lost:
                    res.warnings.append(f"{sheet}.{c}: {lost} value(s) were not valid dates and were ignored.")

        # blank required values
        for c in config.REQUIRED_COLUMNS[sheet]:
            n = int(df[c].isna().sum())
            if n:
                res.warnings.append(f"{sheet}.{c}: {n} blank value(s).")

        # primary key: drop blank / duplicate keys so nothing is double counted
        pk = config.PRIMARY_KEYS[sheet]
        n0 = len(df)
        df = df[df[pk].notna()]
        dup = int(df.duplicated(pk).sum())
        if dup:
            res.warnings.append(f"{sheet}: {dup} duplicate {pk} row(s) removed (first kept) "
                                f"to prevent double counting.")
            df = df.drop_duplicates(pk)
        if len(df) < n0 - dup:
            res.warnings.append(f"{sheet}: {n0 - dup - len(df)} row(s) with blank {pk} removed.")
        if df.empty:
            res.errors.append(f"Sheet '{sheet}' has no usable rows after cleaning.")
        data[sheet] = df.reset_index(drop=True)

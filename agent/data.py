"""Dosya okuma, temizleme ve sütun tanıma."""
from __future__ import annotations

import csv
import io
import re

import pandas as pd

GEO = {"latitude", "longitude", "lat", "lon", "lng", "enlem", "boylam"}
TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def norm(name: str) -> str:
    return str(name).translate(TR).lower().strip()


def words(name: str) -> set[str]:
    return set(re.split(r"[^a-z0-9]+", norm(name)))


def has(name: str, *keys: str) -> bool:
    """Kısa anahtarlar tam kelime, uzunlar kelime başı olarak aranır."""
    return any(w == k or (len(k) > 3 and w.startswith(k)) for w in words(name) for k in keys)


def _read_csv(data: bytes, fixes: list[str]) -> pd.DataFrame:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1254")
        fixes.append("Türkçe karakter kodlaması (Windows-1254) çevrildi.")
    try:
        sep = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t|").delimiter
    except csv.Error:
        sep = ","
    if sep == ",":
        return pd.read_csv(io.StringIO(text))
    fixes.append(f"Ayraç '{'sekme' if sep == chr(9) else sep}' olarak algılandı.")
    df = pd.read_csv(io.StringIO(text), sep=sep, dtype=str)
    for col in df.columns:
        v = df[col].dropna().str.strip()
        if v.empty:
            continue
        if v.str.fullmatch(r"-?(\d+|\d{1,3}(\.\d{3})+)(,\d+)?").all():
            if v.str.contains(r"[.,]").any():
                fixes.append(f"{col}: Türkçe sayı biçimi sayıya çevrildi.")
            df[col] = pd.to_numeric(df[col].str.strip().str.replace(".", "", regex=False).str.replace(",", ".", regex=False))
        elif v.str.fullmatch(r"-?\d+(\.\d+)?").all():
            df[col] = pd.to_numeric(df[col].str.strip())
    return df


def load(data: bytes, file_name: str) -> tuple[pd.DataFrame, list[str]]:
    fixes: list[str] = []
    if file_name.lower().endswith(".csv"):
        df = _read_csv(data, fixes)
    else:
        df = pd.read_excel(io.BytesIO(data))
    df.columns = [str(c).strip() for c in df.columns]
    empty = int(df.isna().all(axis=1).sum())
    if empty:
        df = df.dropna(how="all")
        fixes.append(f"{empty} boş satır silindi.")
    trimmed = 0
    for col in df.columns:
        if not pd.api.types.is_string_dtype(df[col]):
            continue
        new = df[col].map(lambda x: x.strip() if isinstance(x, str) else x)
        trimmed += int(((new != df[col]) & df[col].notna()).sum())
        df[col] = new
        v = new.dropna().astype(str)
        if len(v) and v.str.fullmatch(r"\d{1,2}[./]\d{1,2}[./]\d{4}( .*)?").all():
            df[col] = pd.to_datetime(new, dayfirst=True, format="mixed", errors="coerce")
            fixes.append(f"{col}: gün.ay.yıl tarihleri çevrildi.")
        elif len(v) and has(col, "tarih", "date", "timestamp", "zaman"):
            parsed = pd.to_datetime(new, errors="coerce", format="mixed")
            if parsed.notna().sum() >= 0.9 * len(v):
                df[col] = parsed
    if trimmed:
        fixes.append(f"{trimmed} hücredeki fazla boşluk temizlendi.")
    dups = int(df.duplicated().sum())
    if dups:
        df = df.drop_duplicates()
        fixes.append(f"{dups} birebir tekrar eden satır silindi.")
    return df.reset_index(drop=True), fixes


def profile(df: pd.DataFrame) -> dict[str, list[str]]:
    """Sütunları rollerine ayırır."""
    roles: dict[str, list[str]] = {"date": [], "flag": [], "number": [], "category": [], "ignored": []}
    for c in df.columns:
        s = df[c].dropna()
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            roles["date"].append(c)
        elif norm(c) in GEO or s.empty or s.nunique() < 2:
            roles["ignored"].append(c)
        elif pd.api.types.is_numeric_dtype(df[c]):
            if set(s.unique()) <= {0, 1}:
                roles["flag"].append(c)
            elif has(c, "id", "no", "kod", "code", "year", "yil"):
                roles["category" if s.nunique() <= 60 else "ignored"].append(c)
            else:
                roles["number"].append(c)
        else:
            roles["category" if s.nunique() <= 60 else "ignored"].append(c)
    return roles

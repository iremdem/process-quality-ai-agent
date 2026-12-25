"""Analiz planı: hangi gösterge, hangi kırılımlar. Kural tabanlı öneri; Gemini iyileştirebilir."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import pandas as pd

from .data import has, profile

BAD = ("hata", "hatali", "defect", "fire", "scrap", "iade", "return", "gecik", "delay", "ariza", "fail", "maliyet",
       "cost", "kayip", "loss", "sikayet", "complaint", "bekleme", "wait", "durus", "downtime", "churn", "iptal")
TOTAL = ("uretilen", "uretim", "produced", "toplam", "total", "siparis", "order", "giris", "kontrol", "inspected")
VALUE = ("ciro", "revenue", "satis", "sales", "tutar", "amount", "gelir", "kar", "profit", "adet", "quantity", "qty")
KINDS = ("oran", "ikili", "toplam", "ortalama")


@dataclass
class Plan:
    kind: str                       # oran | ikili | toplam | ortalama
    value: str                      # pay / sayılan sütun
    base: str | None = None         # oran için payda
    date: str | None = None
    dims: list[str] = field(default_factory=list)
    lower_is_better: bool = True
    note: str = ""

    @property
    def title(self) -> str:
        return {"oran": f"{self.value} / {self.base} oranı", "ikili": f"{self.value} oranı",
                "toplam": f"Toplam {self.value}", "ortalama": f"Ortalama {self.value}"}[self.kind]

    def to_dict(self) -> dict:
        return asdict(self)


def valid(plan: Plan, df: pd.DataFrame) -> bool:
    roles = profile(df)
    if plan.kind not in KINDS or plan.value not in roles["number"] + roles["flag"]:
        return False
    if plan.kind == "oran" and (plan.base not in roles["number"] or plan.base == plan.value):
        return False
    if plan.kind == "ikili" and plan.value not in roles["flag"]:
        return False
    return all(d in df.columns for d in plan.dims) and (plan.date is None or plan.date in roles["date"])


def suggest(df: pd.DataFrame) -> Plan | None:
    roles = profile(df)
    numbers, flags = roles["number"], roles["flag"]
    dims = [c for c in roles["category"] + [f for f in flags] if c]
    date = roles["date"][0] if roles["date"] else None

    def first(cols: list[str], keys: tuple) -> str | None:
        return next((c for c in cols if has(c, *keys)), None)

    bad_flag = first(flags, BAD)
    bad_number = first(numbers, BAD)
    base = next((c for c in numbers if has(c, *TOTAL) and c != bad_number), None)
    if bad_number and base and (df[bad_number].fillna(0) <= df[base].fillna(0)).mean() > 0.95:
        plan = Plan("oran", bad_number, base, note="Kötü çıktının toplam içindeki oranı")
    elif bad_flag:
        plan = Plan("ikili", bad_flag, note="Sorunlu kayıtların oranı")
    elif first(numbers, VALUE):
        v = first(numbers, VALUE)
        plan = Plan("toplam", v, lower_is_better=bool(has(v, *BAD)))
    elif bad_number:
        plan = Plan("ortalama", bad_number)
    elif flags:
        plan = Plan("ikili", flags[0])
    elif numbers:
        plan = Plan("ortalama", numbers[0], lower_is_better=False, note="Ana gösterge net değil, lütfen kontrol et")
    else:
        return None
    plan.date = date
    plan.dims = [d for d in dims if d != plan.value][:6]
    return plan

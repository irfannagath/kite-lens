"""Account-specific layouts. A preset is a starting point, not a feature gate."""
from dataclasses import dataclass

SECTIONS = {
    "Overview": {
        "drivers": "Gains, losses and dependence on the largest winner",
        "mix": "Concentration and allocation",
        "movement": "Changes since the previous saved day",
        "balances": "Balance history",
    },
    "Holdings": {
        "impact": "Contribution and weight shifts",
        "close": "Listed change from previous close",
        "prices": "90-day price history on expansion",
    },
}
ALL = tuple(key for group in SECTIONS.values() for key in group)
REVIEW = ("drivers", "mix", "movement", "impact")


@dataclass(frozen=True)
class Preferences:
    preset: str = "review"
    sections: tuple[str, ...] = REVIEW
    theme: str = "system"
    hidden: bool = False
    sync: bool = True

    @classmethod
    def from_form(cls, fields):
        if fields.get("reset") == ["yes"]:
            return cls()
        theme = fields.get("theme", [""])[0]
        preset = fields.get("preset", [""])[0]
        if theme not in ("system", "light", "dark") or preset not in ("review", "deep"):
            raise ValueError
        selected = fields.get("section", [])
        if not set(selected).issubset(ALL):
            raise ValueError
        return cls(preset, tuple(k for k in ALL if k in selected), theme,
                   "hidden" in fields, "sync" in fields)

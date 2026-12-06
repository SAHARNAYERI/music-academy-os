import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo


@dataclass
class Academy:
    name: str = ""
    country: str = "FR"
    address: str = ""
    phone: str = ""
    email: str = ""
    website: str = ""
    manager: str = ""
    currency: str = "EUR"
    timezone: str = "Europe/Paris"
    working_days: list[int] = field(default_factory=lambda: [0, 1, 2, 3, 4])
    opens: str = "09:00"
    closes: str = "20:00"
    backup_folder: str = ""
    tagline: str = ""
    daily_hours: dict[str, list[list[str]]] = field(default_factory=dict)
    date_hours: dict[str, list[list[str]]] = field(default_factory=dict)

    def intervals(self, day):
        day = date.fromisoformat(day) if isinstance(day, str) else day
        if day.isoformat() in self.date_hours:
            return self.date_hours[day.isoformat()]
        return self.daily_hours.get(
            str(day.weekday()),
            [[self.opens, self.closes]] if day.weekday() in self.working_days else [],
        )

    def contains(self, start: datetime, end: datetime):
        if start.tzinfo or end.tzinfo or start.date() != end.date() or end <= start:
            return False
        return any(
            datetime.fromisoformat(f"{start.date()}T{first}") <= start
            and end <= datetime.fromisoformat(f"{start.date()}T{last}")
            for first, last in self.intervals(start.date())
        )

    def validate(self):
        import pycountry

        if not self.name.strip():
            raise ValueError("name_required")
        if not pycountry.countries.get(alpha_2=self.country):
            raise ValueError("country_invalid")
        if not pycountry.currencies.get(alpha_3=self.currency):
            raise ValueError("currency_invalid")
        try:
            ZoneInfo(self.timezone)
        except (KeyError, ValueError) as exc:
            raise ValueError("timezone_invalid") from exc
        if self.email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", self.email):
            raise ValueError("email_invalid")
        if self.website and not re.fullmatch(r"https?://[^\s]+", self.website):
            raise ValueError("website_invalid")
        if (
            not all(
                re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value)
                for value in (self.opens, self.closes)
            )
            or self.opens >= self.closes
            or any(x not in range(7) for x in self.working_days)
        ):
            raise ValueError("hours_invalid")
        for mapping, dated in ((self.daily_hours, False), (self.date_hours, True)):
            if not isinstance(mapping, dict) or len(mapping) > (366 if dated else 7):
                raise ValueError("hours_invalid")
            for key, intervals in mapping.items():
                if not isinstance(key, str):
                    raise ValueError("hours_invalid")
                if dated:
                    try:
                        if date.fromisoformat(key).isoformat() != key:
                            raise ValueError
                    except ValueError as exc:
                        raise ValueError("hours_invalid") from exc
                elif key not in {str(i) for i in range(7)}:
                    raise ValueError("hours_invalid")
                if not isinstance(intervals, list) or len(intervals) > 2:
                    raise ValueError("hours_invalid")
                previous = ""
                for interval in intervals:
                    if (
                        not isinstance(interval, (list, tuple))
                        or len(interval) != 2
                        or any(
                            not isinstance(v, str)
                            or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", v)
                            for v in interval
                        )
                        or interval[0] >= interval[1]
                        or interval[0] < previous
                    ):
                        raise ValueError("hours_invalid")
                    previous = interval[1]


@dataclass
class Theme:
    name: str = "Midnight Sonata"
    primary: str = "#8b7cf8"
    secondary: str = "#172441"
    accent: str = "#5ee0c2"
    font_color: str = "#eef1fb"
    mode: str = "dark"
    background: str = "Aurora"
    background_image: str = ""
    glass: int = 65
    transparency: int = 12
    radius: int = 20
    density: str = "comfortable"
    font: str = "Segoe UI"
    logo: str = ""
    banner: str = ""
    surface_color: str = "#18263a"
    border_color: str = "#9bb4cc"
    background_dim: int = 60
    background_blur: int = 4
    font_size: int = 14
    sidebar_width: int = 220
    shadow: int = 20
    icon_size: int = 22
    simple_navigation: bool = True
    dashboard_style: str = "signature"
    show_profile: bool = True
    chart_color: str = "#4faef4"
    button_style: str = "glow"

    def validate(self):
        if not isinstance(self.font, str) or not re.fullmatch(r"[\w .-]{1,80}", self.font):
            raise ValueError("theme_invalid")
        if any(
            not re.fullmatch(r"#[0-9a-fA-F]{6}", getattr(self, key))
            for key in (
                "primary",
                "secondary",
                "accent",
                "font_color",
                "surface_color",
                "border_color",
                "chart_color",
            )
        ):
            raise ValueError("color_invalid")
        if not (0 <= self.glass <= 100 and 0 <= self.transparency <= 70 and 0 <= self.radius <= 36):
            raise ValueError("theme_invalid")
        if self.mode not in ("dark", "light") or self.density not in ("compact", "comfortable"):
            raise ValueError("theme_invalid")
        for key, low, high in (
            ("background_dim", 0, 95),
            ("background_blur", 0, 20),
            ("font_size", 11, 18),
            ("sidebar_width", 180, 300),
            ("shadow", 0, 40),
            ("icon_size", 16, 32),
        ):
            if not low <= getattr(self, key) <= high:
                raise ValueError("theme_invalid")

        if (
            type(self.simple_navigation) is not bool
            or type(self.show_profile) is not bool
            or self.dashboard_style not in ("signature", "focus")
            or self.button_style not in ("glow", "solid")
        ):
            raise ValueError("theme_invalid")

    def dictionary(self):
        return asdict(self)

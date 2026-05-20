from __future__ import annotations

import argparse
import json
import math
import os
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime
from io import BytesIO
from pathlib import Path
from textwrap import fill
from typing import Any
from zipfile import ZipFile

import pandas as pd

os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib-cache")

SUPPORTED_CSV_SUFFIXES = (".csv", ".txt")
SUPPORTED_EXCEL_SUFFIXES = (".xlsx", ".xls", ".xlsm", ".xlsb", ".ods", ".odf", ".odt")
SUPPORTED_ARCHIVE_SUFFIXES = (".zip",)
SUPPORTED_INPUT_SUFFIXES = (
    *SUPPORTED_CSV_SUFFIXES,
    *SUPPORTED_EXCEL_SUFFIXES,
    *SUPPORTED_ARCHIVE_SUFFIXES,
)
DEFAULT_INPUT_GLOB_PATTERNS = (
    "tran*.xlsx",
    "tran*.xls",
    "tran*.xlsm",
    "tran*.xlsb",
    "tran*.ods",
    "tran*.csv",
    "tran*.txt",
    "tran*.zip",
    "*transaction*.xlsx",
    "*transaction*.xls",
    "*transaction*.xlsm",
    "*transaction*.xlsb",
    "*transaction*.ods",
    "*transaction*.csv",
    "*transaction*.txt",
    "*transaction*.zip",
    "*транзак*.xlsx",
    "*транзак*.xls",
    "*транзак*.xlsm",
    "*транзак*.xlsb",
    "*транзак*.ods",
    "*транзак*.csv",
    "*транзак*.txt",
    "*транзак*.zip",
    "*операц*.xlsx",
    "*операц*.xls",
    "*операц*.xlsm",
    "*операц*.xlsb",
    "*операц*.ods",
    "*операц*.csv",
    "*операц*.txt",
    "*операц*.zip",
    "*trip*.xlsx",
    "*trip*.xls",
    "*trip*.xlsm",
    "*trip*.xlsb",
    "*trip*.ods",
    "*trip*.csv",
    "*trip*.txt",
    "*trip*.zip",
)
DESKTOP_DIR_CANDIDATES = (
    "Desktop",
    "desktop",
    "Рабочий стол",
)
DEFAULT_CARD_CANDIDATES = [
    "9643106503300042177",
    "9643106503300539701",
]


@dataclass
class LoaderWarning:
    code: str
    message: str


@dataclass
class RuleThresholds:
    night_start_hour: int = 0
    night_end_hour: int = 5
    max_school_night_trips: int = 0
    max_trips_per_day: int = 7
    min_trips_in_five_minutes: int = 10
    max_trips_per_minute: int = 1
    max_trips_per_hour: int = 60
    min_routes_in_ten_minutes: int = 5
    min_free_perks: int = 2


@dataclass
class RuleFlag:
    code: str
    title: str
    value: Any
    threshold: str
    message: str
    region: str = "ALL_REGIONS"


@dataclass
class LearnedRuleThreshold:
    region: str
    code: str
    title: str
    metric: str
    operator: str
    value: float
    cards_used: int
    method: str
    baseline: str
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RegionRuleProfile:
    region: str
    sample_size: int
    thresholds: RuleThresholds
    learned_rules: list[LearnedRuleThreshold]
    fallback_used: bool = False
    fallback_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["thresholds"] = asdict(self.thresholds)
        payload["learned_rules"] = [
            learned_rule.to_dict() for learned_rule in self.learned_rules
        ]
        return payload


@dataclass
class BehaviorProfile:
    card_id: str
    region: str
    total_trips: int
    active_days: int
    avg_trips_per_day: float
    median_trips_per_day: float
    max_trips_per_day: int
    unique_routes: int
    unique_terminals: int
    unique_vehicles: int
    unique_transport_companies: int
    free_trip_share: float
    night_trip_share: float
    school_night_trips: int
    median_interval_seconds: float | None
    min_interval_seconds: float | None
    max_trips_in_five_minutes: int
    max_trips_per_minute: int
    max_trips_per_hour: int
    max_routes_in_ten_minutes: int
    free_perk_count: int
    suspicious_rule_count: int = 0
    suspicious_flags: list[RuleFlag] = field(default_factory=list)

    def feature_vector(self) -> dict[str, float]:
        return {
            "total_trips": float(self.total_trips),
            "active_days": float(self.active_days),
            "avg_trips_per_day": self.avg_trips_per_day,
            "median_trips_per_day": self.median_trips_per_day,
            "max_trips_per_day": float(self.max_trips_per_day),
            "unique_routes": float(self.unique_routes),
            "unique_terminals": float(self.unique_terminals),
            "unique_vehicles": float(self.unique_vehicles),
            "unique_transport_companies": float(self.unique_transport_companies),
            "free_trip_share": self.free_trip_share,
            "night_trip_share": self.night_trip_share,
            "school_night_trips": float(self.school_night_trips),
            "median_interval_seconds": float(self.median_interval_seconds or 0.0),
            "min_interval_seconds": float(self.min_interval_seconds or 0.0),
            "max_trips_in_five_minutes": float(self.max_trips_in_five_minutes),
            "max_trips_per_minute": float(self.max_trips_per_minute),
            "max_trips_per_hour": float(self.max_trips_per_hour),
            "max_routes_in_ten_minutes": float(self.max_routes_in_ten_minutes),
            "free_perk_count": float(self.free_perk_count),
            "suspicious_rule_count": float(self.suspicious_rule_count),
        }

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["suspicious_flags"] = [asdict(flag) for flag in self.suspicious_flags]
        return payload


@dataclass
class ReferenceProfile:
    label: str
    sample_size: int
    features: dict[str, float]


@dataclass
class ComparisonResult:
    card_id: str
    typical_distance: float
    anomalous_distance: float
    closer_to: str
    risk_level: str
    conclusion: str
    rule_flags: list[RuleFlag]
    strongest_deviations: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "card_id": self.card_id,
            "typical_distance": round(self.typical_distance, 4),
            "anomalous_distance": round(self.anomalous_distance, 4),
            "closer_to": self.closer_to,
            "risk_level": self.risk_level,
            "conclusion": self.conclusion,
            "rule_flags": [asdict(flag) for flag in self.rule_flags],
            "strongest_deviations": self.strongest_deviations,
        }


class TransactionDataLoader:
    REQUIRED_COLUMNS = [
        "DATE",
        "TRM_ID",
        "ROUTE_NUM",
        "VEHICLE",
        "TRC_ID",
        "TRC_NAME",
        "CAT",
        "CAT_TYPE",
        "PERK",
        "LINK",
        "SUMM",
        "CARD",
        "REGION",
    ]

    STRING_COLUMNS = [
        "TRM_ID",
        "ROUTE_NUM",
        "VEHICLE",
        "TRC_ID",
        "TRC_NAME",
        "CAT",
        "CAT_TYPE",
        "PERK",
        "LINK",
        "CARD",
        "REGION",
    ]

    def __init__(self) -> None:
        self.warnings: list[LoaderWarning] = []

    def load(self, source: str | Path) -> pd.DataFrame:
        path = Path(source)
        if not path.exists():
            raise FileNotFoundError(f"Source file not found: {path}")

        self.warnings.clear()
        return self._load_one(path)

    def load_many(self, sources: list[str | Path]) -> pd.DataFrame:
        if not sources:
            raise ValueError("No input files were provided.")

        self.warnings.clear()
        frames = [self._load_one(Path(source)) for source in sources]
        return pd.concat(frames, ignore_index=True).sort_values(
            ["CARD", "DATE"]
        ).reset_index(drop=True)

    def _load_one(self, path: Path) -> pd.DataFrame:
        if not path.exists():
            raise FileNotFoundError(f"Source file not found: {path}")

        if path.suffix.lower() in SUPPORTED_CSV_SUFFIXES:
            frame = self._load_csv(path)
        elif path.suffix.lower() in SUPPORTED_EXCEL_SUFFIXES:
            frame = self._load_excel(path)
        elif path.suffix.lower() in SUPPORTED_ARCHIVE_SUFFIXES:
            frame = self._load_zip_archive(path)
        else:
            raise ValueError(f"Unsupported source format: {path.suffix}")

        return self._normalize(frame, source_name=path.name)

    def _load_csv(self, path: Path) -> pd.DataFrame:
        return self._read_csv_with_fallback(path)

    def _read_csv_with_fallback(self, source: Path | bytes) -> pd.DataFrame:
        dtype_map = {column: "string" for column in self.STRING_COLUMNS}
        encodings = ("utf-8-sig", "cp1251", "utf-8")
        separators: tuple[str | None, ...] = (";", ",", "\t", None)
        errors: list[str] = []

        for encoding in encodings:
            for separator in separators:
                try:
                    csv_source = BytesIO(source) if isinstance(source, bytes) else source
                    frame = pd.read_csv(
                        csv_source,
                        sep=separator,
                        encoding=encoding,
                        dtype=dtype_map,
                        engine="python" if separator is None else "c",
                    )
                    frame.columns = [str(column).strip() for column in frame.columns]
                    if len(frame.columns) > 1:
                        return frame
                except (UnicodeDecodeError, pd.errors.ParserError, ValueError) as error:
                    errors.append(f"encoding={encoding}, sep={separator}: {error}")

        raise ValueError(
            "CSV file could not be parsed with common encodings/separators. "
            f"Tried: {' | '.join(errors[-5:])}"
        )

    def _load_excel(self, path: Path) -> pd.DataFrame:
        return self._read_excel_with_fallback(path, path.name)

    def _excel_engine_for_suffix(self, source_name: str) -> str | None:
        suffix = Path(source_name).suffix.lower()
        if suffix in {".xlsx", ".xlsm"}:
            return "openpyxl"
        if suffix == ".xls":
            return "xlrd"
        if suffix == ".xlsb":
            return "pyxlsb"
        if suffix in {".ods", ".odf", ".odt"}:
            return "odf"
        return None

    def _read_excel_with_fallback(
        self, source: Path | bytes, source_name: str
    ) -> pd.DataFrame:
        dtype_map = {column: "string" for column in self.STRING_COLUMNS}
        try:
            excel_source = BytesIO(source) if isinstance(source, bytes) else source
            frame = pd.read_excel(
                excel_source,
                dtype=dtype_map,
                engine=self._excel_engine_for_suffix(source_name),
            )
        except ImportError as error:
            raise ImportError(
                f"Cannot read Excel file {source_name}. Install the required pandas engine "
                "for this format: openpyxl for .xlsx/.xlsm, xlrd for .xls, "
                "pyxlsb for .xlsb, odfpy for .ods/.odf/.odt."
            ) from error
        frame.columns = [str(column).strip() for column in frame.columns]
        return frame

    def _load_zip_archive(self, path: Path) -> pd.DataFrame:
        with ZipFile(path) as archive:
            report_candidates = [
                name
                for name in archive.namelist()
                if not name.endswith("/")
                and Path(name).suffix.lower()
                in (*SUPPORTED_CSV_SUFFIXES, *SUPPORTED_EXCEL_SUFFIXES)
            ]
            if not report_candidates:
                raise ValueError(
                    f"No supported CSV/Excel report files found inside archive: {path}"
                )

            frames = []
            for inner_name in report_candidates:
                suffix = Path(inner_name).suffix.lower()
                with archive.open(inner_name) as handle:
                    payload = handle.read()
                if suffix in SUPPORTED_CSV_SUFFIXES:
                    frame = self._read_csv_with_fallback(payload)
                elif suffix in SUPPORTED_EXCEL_SUFFIXES:
                    frame = self._read_excel_with_fallback(payload, inner_name)
                else:
                    continue
                frame["source_file"] = f"{path.name}:{inner_name}"
                frames.append(frame)

            if not frames:
                raise ValueError(
                    f"No readable CSV/Excel report files found inside archive: {path}"
                )
            return pd.concat(frames, ignore_index=True)

    def _normalize(self, frame: pd.DataFrame, source_name: str) -> pd.DataFrame:
        frame = frame.copy()
        frame.columns = [str(column).strip() for column in frame.columns]
        missing = [
            column for column in self.REQUIRED_COLUMNS if column not in frame.columns
        ]
        if missing:
            raise ValueError(f"Missing required columns: {missing}")

        normalized = frame.copy()
        for column in self.STRING_COLUMNS:
            normalized[column] = (
                normalized[column].astype("string").fillna("").str.strip()
            )

        normalized["DATE"] = pd.to_datetime(
            normalized["DATE"], dayfirst=True, errors="coerce"
        )
        invalid_dates = normalized["DATE"].isna().sum()
        if invalid_dates:
            self.warnings.append(
                LoaderWarning(
                    code="invalid_dates",
                    message=f"Skipped {invalid_dates} rows with invalid DATE values.",
                )
            )
            normalized = normalized.dropna(subset=["DATE"]).copy()

        normalized["SUMM"] = pd.to_numeric(normalized["SUMM"], errors="coerce").fillna(
            0
        )
        normalized["CARD"] = normalized["CARD"].astype("string").fillna("").str.strip()
        normalized = normalized[normalized["CARD"] != ""].copy()
        normalized["REGION"] = normalized["REGION"].replace("", "unknown")
        if "source_file" in normalized.columns:
            normalized["source_file"] = (
                normalized["source_file"].astype("string").fillna("").str.strip()
            )
            normalized.loc[normalized["source_file"] == "", "source_file"] = source_name
        else:
            normalized["source_file"] = source_name

        scientific_mask = normalized["CARD"].str.contains("E\\+", case=False, na=False)
        if scientific_mask.any():
            self.warnings.append(
                LoaderWarning(
                    code="card_scientific_notation",
                    message=(
                        "Some CARD values are stored in scientific notation. "
                        "Full card number precision may already be lost in the source file."
                    ),
                )
            )

        normalized["day"] = normalized["DATE"].dt.date
        normalized["hour"] = normalized["DATE"].dt.hour
        normalized["is_free_trip"] = normalized["SUMM"].fillna(0).eq(0)
        normalized["is_school_trip"] = normalized["PERK"].str.contains(
            "school|школь", case=False, na=False
        ) | normalized["CAT_TYPE"].str.contains("school|школь", case=False, na=False)

        return normalized.sort_values(["CARD", "DATE"]).reset_index(drop=True)


class FraudRuleEngine:
    GLOBAL_REGION = "ALL_REGIONS"

    def __init__(
        self,
        thresholds: RuleThresholds | None = None,
        region_profiles: dict[str, RegionRuleProfile] | None = None,
    ) -> None:
        self.thresholds = thresholds or RuleThresholds()
        self.region_profiles = region_profiles or {}

    def thresholds_for_region(self, region: str | None) -> RuleThresholds:
        region_key = region or self.GLOBAL_REGION
        if region_key in self.region_profiles:
            return self.region_profiles[region_key].thresholds
        if self.GLOBAL_REGION in self.region_profiles:
            return self.region_profiles[self.GLOBAL_REGION].thresholds
        return self.thresholds

    def rule_catalog(self, region: str | None = None) -> list[dict[str, str]]:
        thresholds = self.thresholds_for_region(region)
        return [
            {
                "code": "night_school_activity",
                "title": "Ночная активность школьной карты",
                "threshold": f"> {thresholds.max_school_night_trips} поездок с 00:00 до 05:59",
                "description": "Школьная карта ночью используется нетипично и требует проверки.",
            },
            {
                "code": "five_minute_burst",
                "title": "Всплеск активности за 5 минут",
                "threshold": f">= {thresholds.min_trips_in_five_minutes} поездок",
                "description": "Слишком плотная серия валидаций за короткое окно времени.",
            },
            {
                "code": "minute_frequency",
                "title": "Аномально много поездок в минуту",
                "threshold": f"> {thresholds.max_trips_per_minute}",
                "description": "Частота валидаций за минуту выше регионального хвоста распределения.",
            },
            {
                "code": "daily_trip_count",
                "title": "Слишком много поездок за день",
                "threshold": f"> {thresholds.max_trips_per_day}",
                "description": "Дневной объем поездок выше типичного профиля льготника.",
            },
            {
                "code": "hourly_trip_count",
                "title": "Слишком много поездок за час",
                "threshold": f"> {thresholds.max_trips_per_hour}",
                "description": "Почасовая активность несовместима с обычным индивидуальным использованием.",
            },
            {
                "code": "route_diversity_burst",
                "title": "Много маршрутов за 10 минут",
                "threshold": f">= {thresholds.min_routes_in_ten_minutes} маршрутов",
                "description": "Быстрое переключение маршрутов похоже на передачу карты между пассажирами.",
            },
            {
                "code": "multiple_free_perks",
                "title": "Несколько бесплатных льгот на одной карте",
                "threshold": f">= {thresholds.min_free_perks} PERK",
                "description": "Несколько бесплатных PERK на одной карте требуют проверки.",
            },
        ]

    def evaluate_profile(self, profile: BehaviorProfile) -> list[RuleFlag]:
        flags: list[RuleFlag] = []
        thresholds = self.thresholds_for_region(profile.region)
        region = profile.region or self.GLOBAL_REGION

        if profile.school_night_trips > thresholds.max_school_night_trips:
            flags.append(
                RuleFlag(
                    code="night_school_activity",
                    title="Ночная активность школьной карты",
                    value=profile.school_night_trips,
                    threshold=f"> {thresholds.max_school_night_trips} trips from 00:00 to 05:59",
                    message="Школьная карта ночью используется нетипично и требует проверки.",
                    region=region,
                )
            )

        if (
            profile.max_trips_in_five_minutes
            >= thresholds.min_trips_in_five_minutes
        ):
            flags.append(
                RuleFlag(
                    code="five_minute_burst",
                    title="Всплеск активности за 5 минут",
                    value=profile.max_trips_in_five_minutes,
                    threshold=f">= {thresholds.min_trips_in_five_minutes}",
                    message="Слишком плотное использование за 5 минут может указывать на передачу карты или организованный фрод.",
                    region=region,
                )
            )

        if profile.max_trips_per_minute > thresholds.max_trips_per_minute:
            flags.append(
                RuleFlag(
                    code="minute_frequency",
                    title="Аномально много поездок в минуту",
                    value=profile.max_trips_per_minute,
                    threshold=f"> {thresholds.max_trips_per_minute}",
                    message="Частота валидаций за минуту выше регионального хвоста распределения.",
                    region=region,
                )
            )

        if profile.max_trips_per_day > thresholds.max_trips_per_day:
            flags.append(
                RuleFlag(
                    code="daily_trip_count",
                    title="Слишком много поездок за день",
                    value=profile.max_trips_per_day,
                    threshold=f"> {thresholds.max_trips_per_day}",
                    message="Дневной объем поездок выходит за пределы типичного профиля льготника.",
                    region=region,
                )
            )

        if profile.max_trips_per_hour > thresholds.max_trips_per_hour:
            flags.append(
                RuleFlag(
                    code="hourly_trip_count",
                    title="Слишком много поездок за час",
                    value=profile.max_trips_per_hour,
                    threshold=f"> {thresholds.max_trips_per_hour}",
                    message="Почасовой объем поездок плохо совместим с обычным индивидуальным использованием.",
                    region=region,
                )
            )

        if (
            profile.max_routes_in_ten_minutes
            >= thresholds.min_routes_in_ten_minutes
        ):
            flags.append(
                RuleFlag(
                    code="route_diversity_burst",
                    title="Много маршрутов за 10 минут",
                    value=profile.max_routes_in_ten_minutes,
                    threshold=f">= {thresholds.min_routes_in_ten_minutes}",
                    message="Переключение между множеством маршрутов за 10 минут похоже на передачу карты между пассажирами.",
                    region=region,
                )
            )

        if profile.free_perk_count >= thresholds.min_free_perks:
            flags.append(
                RuleFlag(
                    code="multiple_free_perks",
                    title="Несколько бесплатных льгот на одной карте",
                    value=profile.free_perk_count,
                    threshold=f">= {thresholds.min_free_perks}",
                    message="Несколько бесплатных PERK на одной карте требуют проверки на целостность данных или злоупотребление.",
                    region=region,
                )
            )

        return flags


class AdaptiveRegionRuleLearner:
    GLOBAL_REGION = FraudRuleEngine.GLOBAL_REGION

    def __init__(self, min_region_cards: int = 50) -> None:
        self.min_region_cards = min_region_cards

    def learn(self, population_profiles: pd.DataFrame) -> dict[str, RegionRuleProfile]:
        if population_profiles.empty:
            return {
                self.GLOBAL_REGION: self._profile_for_region(
                    self.GLOBAL_REGION, population_profiles
                )
            }

        profiles = {
            self.GLOBAL_REGION: self._profile_for_region(
                self.GLOBAL_REGION, population_profiles
            )
        }
        global_thresholds = profiles[self.GLOBAL_REGION].thresholds

        for region, frame in population_profiles.groupby("region", dropna=False):
            region_name = str(region or "unknown")
            if len(frame) < self.min_region_cards:
                profiles[region_name] = self._fallback_profile(
                    region_name,
                    len(frame),
                    global_thresholds,
                    f"В регионе меньше {self.min_region_cards} карт, поэтому применен общий профиль.",
                )
                continue
            profiles[region_name] = self._profile_for_region(region_name, frame)

        return profiles

    def _profile_for_region(
        self, region: str, frame: pd.DataFrame
    ) -> RegionRuleProfile:
        thresholds = RuleThresholds(
            max_school_night_trips=self._upper_count_threshold(
                frame, "school_night_trips", floor=0
            ),
            max_trips_per_day=self._upper_count_threshold(
                frame, "max_trips_per_day", floor=3
            ),
            min_trips_in_five_minutes=self._lower_alarm_threshold(
                frame, "max_trips_in_five_minutes", floor=3
            ),
            max_trips_per_minute=max(
                1, self._upper_count_threshold(frame, "max_trips_per_minute", floor=1)
            ),
            max_trips_per_hour=self._upper_count_threshold(
                frame, "max_trips_per_hour", floor=6
            ),
            min_routes_in_ten_minutes=self._lower_alarm_threshold(
                frame, "max_routes_in_ten_minutes", floor=2
            ),
            min_free_perks=self._lower_alarm_threshold(
                frame, "free_perk_count", floor=2
            ),
        )
        learned_rules = self._learned_rules(region, frame, thresholds)
        return RegionRuleProfile(
            region=region,
            sample_size=int(len(frame)),
            thresholds=thresholds,
            learned_rules=learned_rules,
        )

    def _fallback_profile(
        self,
        region: str,
        sample_size: int,
        thresholds: RuleThresholds,
        reason: str,
    ) -> RegionRuleProfile:
        profile = self._profile_for_region(region, pd.DataFrame())
        profile.sample_size = sample_size
        profile.thresholds = thresholds
        profile.learned_rules = self._learned_rules(region, pd.DataFrame(), thresholds)
        profile.fallback_used = True
        profile.fallback_reason = reason
        return profile

    def _learned_rules(
        self, region: str, frame: pd.DataFrame, thresholds: RuleThresholds
    ) -> list[LearnedRuleThreshold]:
        cards_used = int(len(frame))
        return [
            self._rule(
                region,
                "night_school_activity",
                "Ночная активность школьной карты",
                "school_night_trips",
                ">",
                thresholds.max_school_night_trips,
                cards_used,
                frame,
                "Если даже региональная статистика не объясняет ночные школьные поездки, карту нужно проверить отдельно.",
            ),
            self._rule(
                region,
                "daily_trip_count",
                "Слишком много поездок за день",
                "max_trips_per_day",
                ">",
                thresholds.max_trips_per_day,
                cards_used,
                frame,
                "Порог ищет хвост распределения дневной активности внутри региона.",
            ),
            self._rule(
                region,
                "five_minute_burst",
                "Всплеск активности за 5 минут",
                "max_trips_in_five_minutes",
                ">=",
                thresholds.min_trips_in_five_minutes,
                cards_used,
                frame,
                "Порог фиксирует короткие серии валидаций, которые плохо похожи на поведение одного пассажира.",
            ),
            self._rule(
                region,
                "minute_frequency",
                "Аномально много поездок в минуту",
                "max_trips_per_minute",
                ">",
                thresholds.max_trips_per_minute,
                cards_used,
                frame,
                "Порог выделяет карты, где минутная частота выходит за региональный хвост.",
            ),
            self._rule(
                region,
                "hourly_trip_count",
                "Слишком много поездок за час",
                "max_trips_per_hour",
                ">",
                thresholds.max_trips_per_hour,
                cards_used,
                frame,
                "Порог показывает карты с почасовой активностью выше регионального фона.",
            ),
            self._rule(
                region,
                "route_diversity_burst",
                "Много маршрутов за 10 минут",
                "max_routes_in_ten_minutes",
                ">=",
                thresholds.min_routes_in_ten_minutes,
                cards_used,
                frame,
                "Порог ловит быстрое переключение маршрутов, которое может указывать на передачу карты или работу через терминал.",
            ),
            self._rule(
                region,
                "multiple_free_perks",
                "Несколько бесплатных льгот на одной карте",
                "free_perk_count",
                ">=",
                thresholds.min_free_perks,
                cards_used,
                frame,
                "Порог выделяет карты, где бесплатные льготы выглядят неоднородно для одной карты.",
            ),
        ]

    def _rule(
        self,
        region: str,
        code: str,
        title: str,
        metric: str,
        operator: str,
        value: float,
        cards_used: int,
        frame: pd.DataFrame,
        explanation: str,
    ) -> LearnedRuleThreshold:
        baseline = self._baseline(frame, metric)
        return LearnedRuleThreshold(
            region=region,
            code=code,
            title=title,
            metric=metric,
            operator=operator,
            value=float(value),
            cards_used=cards_used,
            method="q98 + IQR fence по картам региона",
            baseline=baseline,
            explanation=explanation,
        )

    @staticmethod
    def _upper_count_threshold(frame: pd.DataFrame, metric: str, floor: int) -> int:
        if frame.empty or metric not in frame:
            return floor
        series = pd.to_numeric(frame[metric], errors="coerce").dropna()
        if series.empty:
            return floor
        q75 = float(series.quantile(0.75))
        q98 = float(series.quantile(0.98))
        iqr = max(q75 - float(series.quantile(0.25)), 0.0)
        fence = q75 + 3.0 * iqr if iqr > 0 else q98
        value = max(float(floor), min(q98, fence))
        return int(math.ceil(value))

    @staticmethod
    def _lower_alarm_threshold(frame: pd.DataFrame, metric: str, floor: int) -> int:
        return max(floor, AdaptiveRegionRuleLearner._upper_count_threshold(frame, metric, floor))

    @staticmethod
    def _baseline(frame: pd.DataFrame, metric: str) -> str:
        if frame.empty or metric not in frame:
            return "Недостаточно данных, использован защитный минимум."
        series = pd.to_numeric(frame[metric], errors="coerce").dropna()
        if series.empty:
            return "Недостаточно числовых значений, использован защитный минимум."
        return (
            f"median={series.median():.2f}, q75={series.quantile(0.75):.2f}, "
            f"q98={series.quantile(0.98):.2f}, max={series.max():.2f}"
        )


class BehaviorModelBuilder:
    def __init__(self, rule_engine: FraudRuleEngine | None = None) -> None:
        self.rule_engine = rule_engine or FraudRuleEngine()

    def build_profile(
        self, transactions: pd.DataFrame, card_id: str
    ) -> BehaviorProfile:
        card_frame = transactions.loc[transactions["CARD"] == str(card_id)].copy()
        if card_frame.empty:
            raise ValueError(f"Card {card_id} not found in transactions.")

        return self._build_profile_from_card_frame(card_frame)

    def build_population_profiles(
        self, transactions: pd.DataFrame, evaluate_rules: bool = True
    ) -> pd.DataFrame:
        if transactions.empty:
            return pd.DataFrame()

        frame = transactions.sort_values(["CARD", "DATE"]).copy()
        frame["is_night_trip"] = frame["hour"].between(0, 5)
        frame["school_night_trip"] = frame["is_school_trip"] & frame["is_night_trip"]
        frame["DATE_DIFF_SECONDS"] = (
            frame.groupby("CARD")["DATE"].diff().dt.total_seconds()
        )

        per_card = frame.groupby("CARD", sort=False)
        per_card_day = frame.groupby(["CARD", "day"]).size().rename("daily_trips")

        base = pd.concat(
            [
                per_card.size().rename("total_trips"),
                per_card["REGION"]
                .apply(lambda series: self._mode_non_empty(series, "unknown"))
                .rename("region"),
                per_card["source_file"].nunique().rename("source_files_count"),
                per_card["day"].nunique().rename("active_days"),
                per_card["ROUTE_NUM"].nunique().rename("unique_routes"),
                per_card["TRM_ID"].nunique().rename("unique_terminals"),
                per_card["VEHICLE"]
                .apply(lambda series: series.replace("", pd.NA).dropna().nunique())
                .rename("unique_vehicles"),
                per_card["TRC_NAME"].nunique().rename("unique_transport_companies"),
                per_card["is_free_trip"].mean().rename("free_trip_share"),
                per_card["is_night_trip"].mean().rename("night_trip_share"),
                per_card["school_night_trip"].sum().rename("school_night_trips"),
                per_card["DATE_DIFF_SECONDS"]
                .median()
                .rename("median_interval_seconds"),
                per_card["DATE_DIFF_SECONDS"].min().rename("min_interval_seconds"),
            ],
            axis=1,
        )

        daily_stats = per_card_day.groupby("CARD").agg(["mean", "median", "max"])
        daily_stats.columns = [
            "avg_trips_per_day",
            "median_trips_per_day",
            "max_trips_per_day",
        ]
        base = base.join(daily_stats, how="left")

        minute_peak = (
            frame.assign(minute=frame["DATE"].dt.floor("min"))
            .groupby(["CARD", "minute"])
            .size()
            .groupby("CARD")
            .max()
            .rename("max_trips_per_minute")
        )
        hour_peak = (
            frame.assign(hour_bucket=frame["DATE"].dt.floor("h"))
            .groupby(["CARD", "hour_bucket"])
            .size()
            .groupby("CARD")
            .max()
            .rename("max_trips_per_hour")
        )
        free_perk_count = (
            frame.loc[frame["is_free_trip"]]
            .assign(PERK=frame.loc[frame["is_free_trip"], "PERK"].replace("", pd.NA))
            .dropna(subset=["PERK"])
            .groupby("CARD")["PERK"]
            .nunique()
            .rename("free_perk_count")
        )
        base = (
            base.join(minute_peak, how="left")
            .join(hour_peak, how="left")
            .join(free_perk_count, how="left")
        )

        rolling_metrics = []
        for card_id, card_frame in frame.groupby("CARD", sort=False):
            rolling_metrics.append(
                {
                    "CARD": card_id,
                    "max_trips_in_five_minutes": self._rolling_count(
                        card_frame["DATE"], "5min"
                    ),
                    "max_routes_in_ten_minutes": self._rolling_unique_routes(
                        card_frame[["DATE", "ROUTE_NUM"]], "10min"
                    ),
                }
            )

        rolling_frame = pd.DataFrame(rolling_metrics).set_index("CARD")
        base = base.join(rolling_frame, how="left")

        base = base.fillna(
            {
                "median_interval_seconds": 0.0,
                "min_interval_seconds": 0.0,
                "free_perk_count": 0,
                "max_trips_per_minute": 0,
                "max_trips_per_hour": 0,
                "max_trips_in_five_minutes": 0,
                "max_routes_in_ten_minutes": 0,
            }
        )

        base["card_id"] = base.index.astype(str)
        base["suspicious_rule_count"] = 0
        base["flag_titles"] = ""

        base = base.reset_index(drop=True)
        if not evaluate_rules:
            base["suspicious_rule_count"] = 0
            base["flag_codes"] = ""
            base["flag_titles"] = ""
            base["flag_regions"] = ""
            return base

        return self.apply_rule_flags(base)

    def apply_rule_flags(self, population_profiles: pd.DataFrame) -> pd.DataFrame:
        rows = []
        for row in population_profiles.to_dict(orient="records"):
            flags = []
            profile = self._profile_from_population_row(row)
            flags = self.rule_engine.evaluate_profile(profile)
            row["suspicious_rule_count"] = len(flags)
            row["flag_codes"] = "; ".join(flag.code for flag in flags)
            row["flag_titles"] = "; ".join(flag.title for flag in flags)
            row["flag_regions"] = "; ".join(flag.region for flag in flags)
            rows.append(row)

        return pd.DataFrame(rows)

    def build_reference_profiles(
        self, population_profiles: pd.DataFrame
    ) -> tuple[ReferenceProfile, ReferenceProfile]:
        if population_profiles.empty:
            raise ValueError("Population profiles are empty.")

        feature_columns = self._feature_columns(population_profiles)
        anomalous_mask = population_profiles["suspicious_rule_count"] > 0
        typical_candidates = population_profiles.loc[~anomalous_mask, feature_columns]
        anomalous_candidates = population_profiles.loc[anomalous_mask, feature_columns]

        if typical_candidates.empty:
            typical_candidates = population_profiles.loc[:, feature_columns]

        if anomalous_candidates.empty:
            anomalous_candidates = population_profiles.nlargest(
                max(1, min(50, math.ceil(len(population_profiles) * 0.01))),
                columns=[
                    "max_trips_per_day",
                    "max_trips_in_five_minutes",
                    "max_trips_per_hour",
                ],
            ).loc[:, feature_columns]

        typical_reference = ReferenceProfile(
            label="typical",
            sample_size=len(typical_candidates),
            features=typical_candidates.median(numeric_only=True).to_dict(),
        )
        anomalous_reference = ReferenceProfile(
            label="anomalous",
            sample_size=len(anomalous_candidates),
            features=anomalous_candidates.median(numeric_only=True).to_dict(),
        )
        return typical_reference, anomalous_reference

    def _build_profile_from_card_frame(
        self, card_frame: pd.DataFrame
    ) -> BehaviorProfile:
        card_frame = card_frame.sort_values("DATE").copy()
        daily_counts = card_frame.groupby("day").size()
        intervals = card_frame["DATE"].diff().dt.total_seconds().dropna()
        max_trips_in_five_minutes = self._rolling_count(card_frame["DATE"], "5min")
        max_trips_per_hour = self._bucket_count(card_frame["DATE"], "h")
        max_trips_per_minute = self._bucket_count(card_frame["DATE"], "min")
        max_routes_in_ten_minutes = self._rolling_unique_routes(
            card_frame[["DATE", "ROUTE_NUM"]], "10min"
        )

        profile = BehaviorProfile(
            card_id=str(card_frame["CARD"].iloc[0]),
            region=self._mode_non_empty(card_frame["REGION"], "unknown"),
            total_trips=int(len(card_frame)),
            active_days=int(daily_counts.shape[0]),
            avg_trips_per_day=float(daily_counts.mean()),
            median_trips_per_day=float(daily_counts.median()),
            max_trips_per_day=int(daily_counts.max()),
            unique_routes=int(card_frame["ROUTE_NUM"].nunique()),
            unique_terminals=int(card_frame["TRM_ID"].nunique()),
            unique_vehicles=int(
                card_frame["VEHICLE"].replace("", pd.NA).dropna().nunique()
            ),
            unique_transport_companies=int(card_frame["TRC_NAME"].nunique()),
            free_trip_share=float(card_frame["is_free_trip"].mean()),
            night_trip_share=float(card_frame["hour"].between(0, 5).mean()),
            school_night_trips=int(
                (card_frame["is_school_trip"] & card_frame["hour"].between(0, 5)).sum()
            ),
            median_interval_seconds=self._safe_float(intervals.median()),
            min_interval_seconds=self._safe_float(intervals.min()),
            max_trips_in_five_minutes=max_trips_in_five_minutes,
            max_trips_per_minute=max_trips_per_minute,
            max_trips_per_hour=max_trips_per_hour,
            max_routes_in_ten_minutes=max_routes_in_ten_minutes,
            free_perk_count=int(
                card_frame.loc[card_frame["is_free_trip"], "PERK"]
                .replace("", pd.NA)
                .dropna()
                .nunique()
            ),
        )

        flags = self.rule_engine.evaluate_profile(profile)
        profile.suspicious_flags = flags
        profile.suspicious_rule_count = len(flags)
        return profile

    def _profile_from_population_row(self, row: dict[str, Any]) -> BehaviorProfile:
        return BehaviorProfile(
            card_id=str(row["card_id"]),
            region=str(row.get("region") or "unknown"),
            total_trips=int(row["total_trips"]),
            active_days=int(row["active_days"]),
            avg_trips_per_day=float(row["avg_trips_per_day"]),
            median_trips_per_day=float(row["median_trips_per_day"]),
            max_trips_per_day=int(row["max_trips_per_day"]),
            unique_routes=int(row["unique_routes"]),
            unique_terminals=int(row["unique_terminals"]),
            unique_vehicles=int(row["unique_vehicles"]),
            unique_transport_companies=int(row["unique_transport_companies"]),
            free_trip_share=float(row["free_trip_share"]),
            night_trip_share=float(row["night_trip_share"]),
            school_night_trips=int(row["school_night_trips"]),
            median_interval_seconds=(
                float(row["median_interval_seconds"])
                if row["median_interval_seconds"]
                else None
            ),
            min_interval_seconds=(
                float(row["min_interval_seconds"])
                if row["min_interval_seconds"]
                else None
            ),
            max_trips_in_five_minutes=int(row["max_trips_in_five_minutes"]),
            max_trips_per_minute=int(row["max_trips_per_minute"]),
            max_trips_per_hour=int(row["max_trips_per_hour"]),
            max_routes_in_ten_minutes=int(row["max_routes_in_ten_minutes"]),
            free_perk_count=int(row["free_perk_count"]),
        )

    @staticmethod
    def _rolling_count(timestamps: pd.Series, window: str) -> int:
        if timestamps.empty:
            return 0

        window_delta = pd.Timedelta(window)
        times = list(timestamps.sort_values())
        left = 0
        best = 0
        for right, current_time in enumerate(times):
            while current_time - times[left] > window_delta:
                left += 1
            best = max(best, right - left + 1)
        return best

    @staticmethod
    def _bucket_count(timestamps: pd.Series, bucket: str) -> int:
        if timestamps.empty:
            return 0
        bucket_counts = timestamps.dt.floor(bucket).value_counts()
        return int(bucket_counts.max()) if not bucket_counts.empty else 0

    @staticmethod
    def _rolling_unique_routes(card_frame: pd.DataFrame, window: str) -> int:
        if card_frame.empty:
            return 0

        window_delta = pd.Timedelta(window)
        frame = card_frame.sort_values("DATE").reset_index(drop=True)
        timestamps = frame["DATE"].tolist()
        routes = frame["ROUTE_NUM"].tolist()
        left = 0
        route_counter: Counter[str] = Counter()
        best = 0

        for right, route in enumerate(routes):
            route_counter[route] += 1
            while timestamps[right] - timestamps[left] > window_delta:
                left_route = routes[left]
                route_counter[left_route] -= 1
                if route_counter[left_route] <= 0:
                    route_counter.pop(left_route, None)
                left += 1
            best = max(best, len(route_counter))

        return best

    @staticmethod
    def _feature_columns(frame: pd.DataFrame) -> list[str]:
        return [
            column
            for column in frame.columns
            if column
            not in {
                "card_id",
                "region",
                "source_files_count",
                "flag_codes",
                "flag_titles",
                "flag_regions",
            }
        ]

    @staticmethod
    def _safe_float(value: Any) -> float | None:
        if value is None or pd.isna(value):
            return None
        return float(value)

    @staticmethod
    def _mode_non_empty(series: pd.Series, default: str) -> str:
        cleaned = series.astype("string").fillna("").str.strip()
        cleaned = cleaned[cleaned != ""]
        if cleaned.empty:
            return default
        modes = cleaned.mode()
        return str(modes.iloc[0]) if not modes.empty else default


class BehaviorComparator:
    FEATURE_WEIGHTS = {
        "total_trips": 0.8,
        "active_days": 0.6,
        "avg_trips_per_day": 1.0,
        "median_trips_per_day": 0.75,
        "max_trips_per_day": 1.4,
        "unique_routes": 0.8,
        "unique_terminals": 0.8,
        "unique_vehicles": 0.5,
        "unique_transport_companies": 0.5,
        "free_trip_share": 1.0,
        "night_trip_share": 1.2,
        "school_night_trips": 1.4,
        "median_interval_seconds": 1.1,
        "min_interval_seconds": 1.4,
        "max_trips_in_five_minutes": 1.4,
        "max_trips_per_minute": 1.4,
        "max_trips_per_hour": 1.4,
        "max_routes_in_ten_minutes": 1.1,
        "free_perk_count": 1.1,
        "suspicious_rule_count": 1.5,
    }

    def __init__(self) -> None:
        self.typical_reference: ReferenceProfile | None = None
        self.anomalous_reference: ReferenceProfile | None = None
        self.scales: dict[str, float] = {}

    def fit(
        self,
        population_profiles: pd.DataFrame,
        typical_reference: ReferenceProfile,
        anomalous_reference: ReferenceProfile,
    ) -> None:
        self.typical_reference = typical_reference
        self.anomalous_reference = anomalous_reference

        feature_columns = [
            column
            for column in typical_reference.features
            if column in population_profiles.columns
        ]
        scales: dict[str, float] = {}
        for column in feature_columns:
            q1 = population_profiles[column].quantile(0.25)
            q3 = population_profiles[column].quantile(0.75)
            iqr = float(q3 - q1)
            scales[column] = (
                iqr
                if iqr > 0
                else max(float(population_profiles[column].std() or 0), 1.0)
            )
        self.scales = scales

    def compare(self, profile: BehaviorProfile) -> ComparisonResult:
        if not self.typical_reference or not self.anomalous_reference:
            raise ValueError("Comparator is not fitted.")

        profile_features = profile.feature_vector()
        typical_distance = self._distance(
            profile_features, self.typical_reference.features
        )
        anomalous_distance = self._distance(
            profile_features, self.anomalous_reference.features
        )
        closer_to = self._classify_direction(
            profile, typical_distance, anomalous_distance
        )
        risk_level = self._classify_risk(
            profile, closer_to, typical_distance, anomalous_distance
        )

        strongest_deviations = self._strongest_deviations(profile, top_n=5)
        conclusion = self._build_conclusion(
            profile, closer_to, risk_level, strongest_deviations
        )

        return ComparisonResult(
            card_id=profile.card_id,
            typical_distance=typical_distance,
            anomalous_distance=anomalous_distance,
            closer_to=closer_to,
            risk_level=risk_level,
            conclusion=conclusion,
            rule_flags=profile.suspicious_flags,
            strongest_deviations=strongest_deviations,
        )

    @staticmethod
    def _classify_direction(
        profile: BehaviorProfile,
        typical_distance: float,
        anomalous_distance: float,
    ) -> str:
        if profile.suspicious_rule_count == 0:
            if anomalous_distance < typical_distance * 0.85:
                return "anomalous"
            return "typical"

        if anomalous_distance < typical_distance:
            return "anomalous"
        return "typical"

    @staticmethod
    def _classify_risk(
        profile: BehaviorProfile,
        closer_to: str,
        typical_distance: float,
        anomalous_distance: float,
    ) -> str:
        if profile.suspicious_rule_count >= 2:
            return "high"

        if profile.suspicious_rule_count == 1:
            return "medium"

        if closer_to == "anomalous" and anomalous_distance < typical_distance * 0.7:
            return "medium"

        return "low"

    def _distance(self, left: dict[str, float], right: dict[str, float]) -> float:
        total_weight = 0.0
        weighted_distance = 0.0

        for feature, reference_value in right.items():
            scale = self.scales.get(feature, 1.0)
            weight = self.FEATURE_WEIGHTS.get(feature, 1.0)
            left_value = left.get(feature)
            if left_value is None or reference_value is None:
                continue
            weighted_distance += (
                abs(left_value - reference_value) / max(scale, 1.0) * weight
            )
            total_weight += weight

        if total_weight == 0:
            return 0.0
        return weighted_distance / total_weight

    def _strongest_deviations(
        self, profile: BehaviorProfile, top_n: int = 5
    ) -> list[str]:
        if not self.typical_reference:
            return []

        feature_labels = {
            "total_trips": "Всего поездок",
            "active_days": "Активных дней",
            "avg_trips_per_day": "Среднее поездок в день",
            "median_trips_per_day": "Медиана поездок в день",
            "max_trips_per_day": "Максимум поездок в день",
            "unique_routes": "Уникальных маршрутов",
            "unique_terminals": "Уникальных терминалов",
            "unique_vehicles": "Уникальных ТС",
            "unique_transport_companies": "Уникальных перевозчиков",
            "free_trip_share": "Доля бесплатных поездок",
            "night_trip_share": "Доля ночных поездок",
            "school_night_trips": "Ночные школьные поездки",
            "median_interval_seconds": "Медианный интервал, сек",
            "min_interval_seconds": "Минимальный интервал, сек",
            "max_trips_in_five_minutes": "Пик за 5 минут",
            "max_trips_per_minute": "Пик за минуту",
            "max_trips_per_hour": "Пик за час",
            "max_routes_in_ten_minutes": "Маршруты за 10 минут",
            "free_perk_count": "Количество бесплатных льгот",
            "suspicious_rule_count": "Количество правил",
        }

        deviations = []
        profile_features = profile.feature_vector()
        for feature, typical_value in self.typical_reference.features.items():
            scale = self.scales.get(feature, 1.0)
            profile_value = profile_features.get(feature, 0.0)
            normalized_gap = abs(profile_value - typical_value) / max(scale, 1.0)
            deviations.append((normalized_gap, feature, profile_value, typical_value))

        deviations.sort(reverse=True)
        result = []
        for _, feature, profile_value, typical_value in deviations[:top_n]:
            result.append(
                f"{feature_labels.get(feature, feature)}: {round(profile_value, 2)} vs типовой {round(float(typical_value), 2)}"
            )
        return result

    @staticmethod
    def _build_conclusion(
        profile: BehaviorProfile,
        closer_to: str,
        risk_level: str,
        strongest_deviations: list[str],
    ) -> str:
        if closer_to == "anomalous":
            direction = "Поведение ближе к аномальному эталонному профилю."
        else:
            direction = "Поведение ближе к типовому эталонному профилю."

        if risk_level == "high":
            recommendation = "Карту стоит проверить в приоритетном порядке."
        elif risk_level == "medium":
            recommendation = (
                "Карта находится в пограничной зоне и требует проверки аналитиком."
            )
        else:
            recommendation = "Сильный сигнал фрода по этой карте не обнаружен."

        deviations = strongest_deviations[:3]
        if deviations:
            deviation_text = " Ключевые отклонения: " + "; ".join(deviations) + "."
        else:
            deviation_text = ""

        return f"{direction} {recommendation}{deviation_text}"


class VisualizationAdvisor:
    def suggest(self) -> list[str]:
        return [
            "Гистограмма поездок на карту в день с адаптивным региональным порогом.",
            "Почасовая активность выбранной карты, чтобы увидеть пики использования.",
            "Сравнение профиля карты с типовым и аномальным эталоном.",
            "Таймлайн по маршрутам для выбранной карты, чтобы увидеть быстрые переключения.",
            "Рейтинг самых подозрительных карт с ключевыми аномальными метриками.",
        ]

    @staticmethod
    def _set_style(plt_module: Any) -> None:
        plt_module.rcParams.update(
            {
                "font.family": "DejaVu Sans",
                "axes.facecolor": "#F7FAFF",
                "figure.facecolor": "white",
                "axes.edgecolor": "#D7E3F4",
                "axes.labelcolor": "#16324F",
                "xtick.color": "#16324F",
                "ytick.color": "#16324F",
                "text.color": "#16324F",
                "axes.titleweight": "bold",
                "axes.titlesize": 18,
                "axes.labelsize": 12,
                "grid.color": "#DDE7F3",
                "grid.alpha": 0.9,
            }
        )

    def plot_daily_trip_distribution(
        self,
        transactions: pd.DataFrame,
        threshold: int = 7,
        title: str | None = None,
    ) -> Any:
        import matplotlib.pyplot as plt

        self._set_style(plt)
        per_card_day = (
            transactions.groupby(["CARD", "day"]).size().rename("trips").reset_index()
        )
        clip_value = max(threshold + 3, int(per_card_day["trips"].quantile(0.995)))
        display_trips = per_card_day["trips"].clip(upper=clip_value)
        figure, axis = plt.subplots(figsize=(11.69, 8.27))
        axis.hist(
            display_trips, bins=30, color="#1D63E1", edgecolor="#0F2F5C", alpha=0.88
        )
        axis.axvline(
            threshold,
            color="#E63946",
            linestyle="--",
            linewidth=2.5,
            label=f"Порог {threshold}",
        )
        axis.set_title(title or "Распределение поездок на карту в день")
        axis.set_xlabel("Количество поездок")
        axis.set_ylabel("Количество карт")
        axis.grid(axis="y")
        axis.legend()
        if per_card_day["trips"].max() > clip_value:
            axis.text(
                0.99,
                0.95,
                f"Хвост обрезан на {clip_value}+ для читаемости",
                transform=axis.transAxes,
                ha="right",
                va="top",
                fontsize=10,
                color="#516B88",
            )
        figure.tight_layout()
        return figure

    def plot_profile_comparison(
        self,
        profile: BehaviorProfile,
        typical_reference: ReferenceProfile,
        anomalous_reference: ReferenceProfile,
        feature_subset: list[str] | None = None,
    ) -> Any:
        import matplotlib.pyplot as plt

        self._set_style(plt)
        feature_subset = feature_subset or [
            "avg_trips_per_day",
            "max_trips_per_day",
            "max_trips_in_five_minutes",
            "max_trips_per_minute",
            "max_trips_per_hour",
            "max_routes_in_ten_minutes",
            "free_trip_share",
            "night_trip_share",
        ]

        comparison = pd.DataFrame(
            {
                "feature": feature_subset,
                "new_user": [
                    profile.feature_vector()[feature] for feature in feature_subset
                ],
                "typical": [
                    typical_reference.features.get(feature, 0.0)
                    for feature in feature_subset
                ],
                "anomalous": [
                    anomalous_reference.features.get(feature, 0.0)
                    for feature in feature_subset
                ],
            }
        ).set_index("feature")

        rename_map = {
            "avg_trips_per_day": "Среднее/день",
            "max_trips_per_day": "Максимум/день",
            "max_trips_in_five_minutes": "Пик за 5 минут",
            "max_trips_per_minute": "Пик за минуту",
            "max_trips_per_hour": "Пик за час",
            "max_routes_in_ten_minutes": "Маршруты за 10 минут",
            "free_trip_share": "Доля бесплатных",
            "night_trip_share": "Доля ночных",
        }
        comparison = comparison.rename(index=rename_map)

        figure, axis = plt.subplots(figsize=(11.69, 8.27))
        comparison.plot(
            kind="bar", ax=axis, width=0.82, color=["#1D63E1", "#8FB8FF", "#FF7A59"]
        )
        axis.set_title(f"Сравнение профиля карты {profile.card_id}")
        axis.set_ylabel("Значение метрики")
        axis.set_xlabel("")
        axis.tick_params(axis="x", rotation=35)
        axis.grid(axis="y")
        axis.legend(["Новая карта", "Типовой профиль", "Аномальный профиль"])
        figure.tight_layout()
        return figure

    def plot_card_hourly_activity(
        self, card_transactions: pd.DataFrame, card_id: str
    ) -> Any:
        import matplotlib.pyplot as plt

        self._set_style(plt)
        hourly = (
            card_transactions.groupby(card_transactions["DATE"].dt.hour)
            .size()
            .reindex(range(24), fill_value=0)
        )
        max_hour = int(hourly.idxmax())

        figure, axis = plt.subplots(figsize=(11.69, 8.27))
        colors = ["#9EC5FE"] * 24
        colors[max_hour] = "#1D63E1"
        axis.bar(hourly.index, hourly.values, color=colors, edgecolor="#0F2F5C")
        axis.set_title(f"Почасовая активность карты {card_id}")
        axis.set_xlabel("Час суток")
        axis.set_ylabel("Количество поездок")
        axis.set_xticks(range(24))
        axis.grid(axis="y")
        axis.text(
            0.99,
            0.95,
            f"Пиковый час: {max_hour:02d}:00",
            transform=axis.transAxes,
            ha="right",
            va="top",
            fontsize=11,
            color="#16324F",
        )
        figure.tight_layout()
        return figure

    def plot_card_route_timeline(
        self, card_transactions: pd.DataFrame, card_id: str
    ) -> Any:
        import matplotlib.dates as mdates
        import matplotlib.pyplot as plt

        self._set_style(plt)
        frame = card_transactions.sort_values("DATE").copy()
        if len(frame) > 1800:
            step = max(1, len(frame) // 1800)
            frame = frame.iloc[::step].copy()

        route_labels = frame["ROUTE_NUM"].astype(str)
        route_codes, unique_routes = pd.factorize(route_labels)

        figure, axis = plt.subplots(figsize=(11.69, 8.27))
        scatter = axis.scatter(
            frame["DATE"],
            route_codes,
            c=frame["DATE"].dt.hour,
            cmap="viridis",
            s=26,
            alpha=0.75,
            edgecolors="none",
        )
        axis.set_title(f"Таймлайн поездок карты {card_id} по маршрутам")
        axis.set_xlabel("Время")
        axis.set_ylabel("Маршрут")
        axis.grid(axis="x")
        axis.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))

        if len(unique_routes) <= 12:
            axis.set_yticks(range(len(unique_routes)))
            axis.set_yticklabels(unique_routes)
        else:
            axis.set_yticks([])
            axis.text(
                0.99,
                0.92,
                f"Уникальных маршрутов: {len(unique_routes)}",
                transform=axis.transAxes,
                ha="right",
                va="top",
                fontsize=11,
                color="#516B88",
            )

        colorbar = figure.colorbar(scatter, ax=axis, pad=0.02)
        colorbar.set_label("Час суток")
        figure.tight_layout()
        return figure

    def plot_top_suspicious_cards(self, top_cards: pd.DataFrame) -> Any:
        import matplotlib.pyplot as plt

        self._set_style(plt)
        frame = top_cards.copy().head(10).iloc[::-1]
        labels = frame["card_id"].astype(str).tolist()
        values = frame["max_trips_per_day"].tolist()

        figure, axis = plt.subplots(figsize=(11.69, 8.27))
        colors = [
            plt.cm.Blues(0.45 + 0.45 * idx / max(1, len(frame) - 1))
            for idx in range(len(frame))
        ]
        bars = axis.barh(labels, values, color=colors, edgecolor="#0F2F5C")
        axis.set_title("Топ подозрительных карт по дневной активности")
        axis.set_xlabel("Максимум поездок за день")
        axis.set_ylabel("Карта")
        axis.grid(axis="x")

        for bar, rule_count in zip(bars, frame["suspicious_rule_count"]):
            axis.text(
                bar.get_width(),
                bar.get_y() + bar.get_height() / 2,
                f"  {int(bar.get_width())} | правил: {int(rule_count)}",
                va="center",
                ha="left",
                fontsize=10,
            )

        figure.tight_layout()
        return figure

    def plot_rule_counts(self, rule_stats: pd.DataFrame) -> Any:
        import matplotlib.pyplot as plt

        self._set_style(plt)
        frame = rule_stats.copy().sort_values("cards_hit", ascending=True)
        figure, axis = plt.subplots(figsize=(11.69, 8.27))
        bars = axis.barh(
            frame["title"], frame["cards_hit"], color="#FF7A59", edgecolor="#7A2F1D"
        )
        axis.set_title("Сколько карт попало под каждое правило")
        axis.set_xlabel("Количество карт")
        axis.set_ylabel("Правило")
        axis.grid(axis="x")
        for bar, share in zip(bars, frame["share_of_cards"]):
            axis.text(
                bar.get_width(),
                bar.get_y() + bar.get_height() / 2,
                f"  {int(bar.get_width())} | {share:.1%}",
                va="center",
                ha="left",
                fontsize=10,
            )
        figure.tight_layout()
        return figure

    def plot_learned_thresholds(self, learned_rules: pd.DataFrame) -> Any:
        import matplotlib.pyplot as plt

        self._set_style(plt)
        metrics = {
            "max_trips_per_day": "поездок/день",
            "max_trips_in_five_minutes": "поездок/5 минут",
            "max_trips_per_hour": "поездок/час",
            "max_routes_in_ten_minutes": "маршрутов/10 минут",
        }
        frame = learned_rules.loc[
            learned_rules["metric"].isin(metrics.keys())
            & learned_rules["region"].ne(FraudRuleEngine.GLOBAL_REGION)
        ].copy()
        if frame.empty:
            frame = learned_rules.loc[
                learned_rules["metric"].isin(metrics.keys())
            ].copy()
        sample_order = (
            frame.groupby("region")["region_sample_size"]
            .max()
            .sort_values(ascending=False)
            .head(8)
            .index
        )
        frame = frame.loc[frame["region"].isin(sample_order)].copy()
        pivot = frame.pivot_table(
            index="region",
            columns="metric",
            values="value",
            aggfunc="first",
        ).rename(columns=metrics)
        pivot = pivot.loc[[region for region in sample_order if region in pivot.index]]

        figure, axis = plt.subplots(figsize=(11.69, 8.27))
        pivot.plot(kind="bar", ax=axis, width=0.82)
        axis.set_title("Адаптивные пороги по регионам")
        axis.set_xlabel("Регион")
        axis.set_ylabel("Значение порога")
        axis.tick_params(axis="x", rotation=25)
        axis.grid(axis="y")
        axis.legend(title="Метрика")
        figure.tight_layout()
        return figure

    def plot_top_suspicious_routes(self, routes: pd.DataFrame) -> Any:
        import matplotlib.pyplot as plt

        self._set_style(plt)
        frame = routes.copy().head(10).iloc[::-1]
        labels = frame["ROUTE_NUM"].astype(str)
        values = frame["suspicious_tx"]
        figure, axis = plt.subplots(figsize=(11.69, 8.27))
        bars = axis.barh(labels, values, color="#2A7AB9", edgecolor="#16425B")
        axis.set_title("Маршруты с наибольшим числом подозрительных транзакций")
        axis.set_xlabel("Подозрительные транзакции")
        axis.set_ylabel("Маршрут")
        axis.grid(axis="x")
        for bar, share in zip(bars, frame["suspicious_share"]):
            axis.text(
                bar.get_width(),
                bar.get_y() + bar.get_height() / 2,
                f"  {int(bar.get_width())} | доля {share:.1%}",
                va="center",
                ha="left",
                fontsize=10,
            )
        figure.tight_layout()
        return figure

    def plot_top_suspicious_terminals(self, terminals: pd.DataFrame) -> Any:
        import matplotlib.pyplot as plt

        self._set_style(plt)
        frame = terminals.copy().head(10).iloc[::-1]
        labels = frame["TRM_ID"].astype(str)
        values = frame["risk_score"]
        figure, axis = plt.subplots(figsize=(11.69, 8.27))
        bars = axis.barh(labels, values, color="#6C8AE4", edgecolor="#243B6B")
        axis.set_title("Терминалы, требующие отдельной проверки")
        axis.set_xlabel("Сводный риск-скор")
        axis.set_ylabel("Терминал")
        axis.grid(axis="x")
        for bar, rule_count in zip(bars, frame["terminal_rule_count"]):
            axis.text(
                bar.get_width(),
                bar.get_y() + bar.get_height() / 2,
                f"  правил: {int(rule_count)}",
                va="center",
                ha="left",
                fontsize=10,
            )
        figure.tight_layout()
        return figure


class MishukovBehaviorAnalyzer:
    def __init__(
        self,
        loader: TransactionDataLoader | None = None,
        model_builder: BehaviorModelBuilder | None = None,
        adaptive_rule_learner: AdaptiveRegionRuleLearner | None = None,
        comparator: BehaviorComparator | None = None,
        visualization_advisor: VisualizationAdvisor | None = None,
    ) -> None:
        self.loader = loader or TransactionDataLoader()
        self.model_builder = model_builder or BehaviorModelBuilder()
        self.adaptive_rule_learner = adaptive_rule_learner or AdaptiveRegionRuleLearner()
        self.comparator = comparator or BehaviorComparator()
        self.visualization_advisor = visualization_advisor or VisualizationAdvisor()
        self.transactions: pd.DataFrame | None = None
        self.population_profiles: pd.DataFrame | None = None
        self.typical_reference: ReferenceProfile | None = None
        self.anomalous_reference: ReferenceProfile | None = None
        self.region_rule_profiles: dict[str, RegionRuleProfile] = {}
        self.input_sources: list[Path] = []

    def fit(self, source: str | Path | list[str | Path]) -> "MishukovBehaviorAnalyzer":
        self.input_sources = self._resolve_sources(source)
        self.transactions = self.loader.load_many(self.input_sources)
        base_population_profiles = self.model_builder.build_population_profiles(
            self.transactions, evaluate_rules=False
        )
        self.region_rule_profiles = self.adaptive_rule_learner.learn(
            base_population_profiles
        )
        self.model_builder.rule_engine = FraudRuleEngine(
            region_profiles=self.region_rule_profiles
        )
        self.population_profiles = self.model_builder.apply_rule_flags(
            base_population_profiles
        )
        self.typical_reference, self.anomalous_reference = (
            self.model_builder.build_reference_profiles(self.population_profiles)
        )
        self.comparator.fit(
            self.population_profiles, self.typical_reference, self.anomalous_reference
        )
        return self

    def _resolve_sources(self, source: str | Path | list[str | Path]) -> list[Path]:
        if isinstance(source, (list, tuple)):
            sources = [Path(item).expanduser() for item in source]
        else:
            raw_source = str(source)
            if "," in raw_source:
                sources = [
                    Path(part.strip()).expanduser()
                    for part in raw_source.split(",")
                    if part.strip()
                ]
            else:
                path = Path(raw_source).expanduser()
                if path.is_dir():
                    sources = self._files_from_directory(path)
                else:
                    sources = [path]

        resolved = []
        seen = set()
        for path in sources:
            if path.suffix.lower() not in SUPPORTED_INPUT_SUFFIXES:
                continue
            candidate = path.resolve()
            if candidate not in seen:
                seen.add(candidate)
                resolved.append(candidate)
        if not resolved:
            raise ValueError(
                "Не найдено ни одного входного файла .csv/.txt/.xlsx/.xls/.xlsm/.xlsb/.zip."
            )
        if len(resolved) > 31:
            raise ValueError(
                f"Передано {len(resolved)} файлов. Максимум для одного запуска: 31."
            )
        return sorted(resolved)

    @staticmethod
    def _files_from_directory(directory: Path) -> list[Path]:
        return sorted(
            path
            for path in directory.iterdir()
            if path.is_file() and path.suffix.lower() in SUPPORTED_INPUT_SUFFIXES
        )

    def build_behavior_model_for_new_user(self, card_id: str) -> BehaviorProfile:
        if self.transactions is None:
            raise ValueError("Analyzer is not fitted.")
        return self.model_builder.build_profile(self.transactions, card_id)

    def compare_behavior_model(self, card_id: str) -> ComparisonResult:
        profile = self.build_behavior_model_for_new_user(card_id)
        return self.comparator.compare(profile)

    def get_card_transactions(self, card_id: str) -> pd.DataFrame:
        if self.transactions is None:
            raise ValueError("Analyzer is not fitted.")
        card_frame = self.transactions.loc[
            self.transactions["CARD"] == str(card_id)
        ].copy()
        if card_frame.empty:
            raise ValueError(f"Card {card_id} not found in transactions.")
        return card_frame.sort_values("DATE").reset_index(drop=True)

    def top_suspicious_cards(self, top_n: int = 10) -> pd.DataFrame:
        if self.population_profiles is None:
            raise ValueError("Analyzer is not fitted.")

        ranking_columns = [
            "suspicious_rule_count",
            "max_trips_per_day",
            "max_trips_in_five_minutes",
            "max_trips_per_hour",
            "max_trips_per_minute",
        ]
        return (
            self.population_profiles.sort_values(ranking_columns, ascending=False)
            .head(top_n)
            .reset_index(drop=True)
        )

    def export_analysis(self, card_id: str) -> dict[str, Any]:
        profile = self.build_behavior_model_for_new_user(card_id)
        comparison = self.compare_behavior_model(card_id)
        return {
            "loader_warnings": [asdict(warning) for warning in self.loader.warnings],
            "profile": profile.to_dict(),
            "comparison": comparison.to_dict(),
            "visualization_suggestions": self.visualization_advisor.suggest(),
        }

    def suspicious_card_ids(self) -> list[str]:
        if self.population_profiles is None:
            raise ValueError("Analyzer is not fitted.")
        frame = self.population_profiles.loc[
            self.population_profiles["suspicious_rule_count"] > 0, "card_id"
        ]
        return frame.astype(str).tolist()

    def rule_statistics(self) -> pd.DataFrame:
        if self.population_profiles is None:
            raise ValueError("Analyzer is not fitted.")

        frame = self.population_profiles.copy()
        total_cards = len(frame)
        flag_codes = frame["flag_codes"].fillna("").astype(str)

        rows = []
        has_regional_rules = len(self.region_rule_profiles) > 1
        for item in self.model_builder.rule_engine.rule_catalog():
            hit_count = int(flag_codes.str.contains(item["code"], regex=False).sum())
            threshold = item["threshold"]
            if has_regional_rules:
                threshold = f"адаптивный по региону; общий профиль: {threshold}"
            rows.append(
                {
                    "code": item["code"],
                    "title": item["title"],
                    "threshold": threshold,
                    "description": item["description"],
                    "cards_hit": hit_count,
                    "share_of_cards": hit_count / total_cards if total_cards else 0.0,
                }
            )

        return (
            pd.DataFrame(rows)
            .sort_values(["cards_hit", "title"], ascending=[False, True])
            .reset_index(drop=True)
        )

    def suspicious_routes(self, top_n: int = 10) -> pd.DataFrame:
        if self.transactions is None or self.population_profiles is None:
            raise ValueError("Analyzer is not fitted.")

        suspicious_ids = set(self.suspicious_card_ids())
        tx = self.transactions.copy()
        tx["is_suspicious_card"] = tx["CARD"].isin(suspicious_ids)
        tx["minute_bucket"] = tx["DATE"].dt.floor("min")

        minute_peak = (
            tx.groupby(["ROUTE_NUM", "minute_bucket"])
            .size()
            .groupby("ROUTE_NUM")
            .max()
            .rename("peak_tx_per_minute")
        )
        carrier_counts = (
            tx.groupby(["ROUTE_NUM", "TRC_NAME"]).size().rename("count").reset_index()
        )
        carrier_idx = carrier_counts.groupby("ROUTE_NUM")["count"].idxmax()
        main_carrier = (
            carrier_counts.loc[carrier_idx]
            .set_index("ROUTE_NUM")["TRC_NAME"]
            .rename("main_carrier")
        )

        route = tx.groupby("ROUTE_NUM").agg(
            total_tx=("CARD", "size"),
            unique_cards=("CARD", "nunique"),
            suspicious_cards=(
                "CARD",
                lambda series: series[series.isin(suspicious_ids)].nunique(),
            ),
            suspicious_tx=("is_suspicious_card", "sum"),
            free_trip_share=("is_free_trip", "mean"),
            terminal_count=("TRM_ID", "nunique"),
        )
        route = route.join(minute_peak, how="left").join(main_carrier, how="left")
        route["suspicious_share"] = route["suspicious_tx"] / route["total_tx"]
        route["risk_score"] = (
            route["suspicious_cards"] * 2.0
            + route["suspicious_share"] * 100.0
            + route["peak_tx_per_minute"].fillna(0) * 0.6
            + route["free_trip_share"] * 10.0
        )
        route_thresholds = {
            "suspicious_share": self._distribution_threshold(
                route["suspicious_share"], floor=0.05
            ),
            "suspicious_cards": self._distribution_threshold(
                route["suspicious_cards"], floor=3
            ),
            "peak_tx_per_minute": self._distribution_threshold(
                route["peak_tx_per_minute"], floor=3
            ),
            "free_trip_share": self._distribution_threshold(
                route["free_trip_share"], floor=0.25
            ),
        }
        route["reasons"] = route.apply(
            lambda row: self._route_reasons(row, route_thresholds), axis=1
        )
        route = route.reset_index().sort_values(
            ["risk_score", "suspicious_tx", "peak_tx_per_minute"],
            ascending=False,
        )
        return route.head(top_n).reset_index(drop=True)

    def suspicious_terminals(self, top_n: int = 10) -> pd.DataFrame:
        if self.transactions is None or self.population_profiles is None:
            raise ValueError("Analyzer is not fitted.")

        suspicious_ids = set(self.suspicious_card_ids())
        tx = self.transactions.copy()
        tx["is_suspicious_card"] = tx["CARD"].isin(suspicious_ids)
        tx["minute_bucket"] = tx["DATE"].dt.floor("min")

        minute_peak = (
            tx.groupby(["TRM_ID", "minute_bucket"])
            .size()
            .groupby("TRM_ID")
            .max()
            .rename("peak_tx_per_minute")
        )
        dominant_card_share = (
            tx.groupby(["TRM_ID", "CARD"])
            .size()
            .groupby("TRM_ID")
            .max()
            .div(tx.groupby("TRM_ID").size())
            .rename("dominant_card_share")
        )

        terminal = tx.groupby("TRM_ID").agg(
            total_tx=("CARD", "size"),
            unique_cards=("CARD", "nunique"),
            suspicious_cards=(
                "CARD",
                lambda series: series[series.isin(suspicious_ids)].nunique(),
            ),
            suspicious_tx=("is_suspicious_card", "sum"),
            free_trip_share=("is_free_trip", "mean"),
            route_count=("ROUTE_NUM", "nunique"),
        )
        terminal = terminal.join(minute_peak, how="left").join(
            dominant_card_share, how="left"
        )
        terminal["suspicious_share"] = terminal["suspicious_tx"] / terminal["total_tx"]
        terminal_thresholds = {
            "dominant_card_share": self._distribution_threshold(
                terminal["dominant_card_share"], floor=0.2
            ),
            "peak_tx_per_minute": self._distribution_threshold(
                terminal["peak_tx_per_minute"], floor=3
            ),
            "free_trip_share": self._distribution_threshold(
                terminal["free_trip_share"], floor=0.5
            ),
            "suspicious_share": self._distribution_threshold(
                terminal["suspicious_share"], floor=0.05
            ),
        }
        terminal["terminal_rule_count"] = (
            terminal["dominant_card_share"]
            .ge(terminal_thresholds["dominant_card_share"])
            .astype(int)
            + terminal["peak_tx_per_minute"]
            .ge(terminal_thresholds["peak_tx_per_minute"])
            .astype(int)
            + (
                terminal["free_trip_share"].ge(terminal_thresholds["free_trip_share"])
            ).astype(int)
            + terminal["suspicious_share"]
            .ge(terminal_thresholds["suspicious_share"])
            .astype(int)
        )
        terminal["risk_score"] = (
            terminal["terminal_rule_count"] * 10.0
            + terminal["suspicious_share"] * 100.0
            + terminal["peak_tx_per_minute"].fillna(0) * 0.5
        )
        terminal["reasons"] = terminal.apply(
            lambda row: self._terminal_reasons(row, terminal_thresholds), axis=1
        )
        terminal = terminal.reset_index().sort_values(
            ["risk_score", "suspicious_tx", "peak_tx_per_minute"],
            ascending=False,
        )
        return terminal.head(top_n).reset_index(drop=True)

    def carrier_summary(self, top_n: int = 10) -> pd.DataFrame:
        if self.transactions is None or self.population_profiles is None:
            raise ValueError("Analyzer is not fitted.")

        suspicious_ids = set(self.suspicious_card_ids())
        tx = self.transactions.copy()
        tx["is_suspicious_card"] = tx["CARD"].isin(suspicious_ids)

        carrier = tx.groupby("TRC_NAME").agg(
            total_tx=("CARD", "size"),
            suspicious_tx=("is_suspicious_card", "sum"),
            routes=("ROUTE_NUM", "nunique"),
            terminals=("TRM_ID", "nunique"),
            free_trip_share=("is_free_trip", "mean"),
        )
        carrier["suspicious_share"] = carrier["suspicious_tx"] / carrier["total_tx"]
        carrier["risk_score"] = (
            carrier["suspicious_share"] * 100.0 + carrier["suspicious_tx"] / 50.0
        )
        return (
            carrier.reset_index()
            .sort_values(
                ["risk_score", "suspicious_tx"],
                ascending=False,
            )
            .head(top_n)
            .reset_index(drop=True)
        )

    def dataset_summary(self, top_n: int = 10) -> dict[str, Any]:
        if self.transactions is None or self.population_profiles is None:
            raise ValueError("Analyzer is not fitted.")

        suspicious_ids = self.suspicious_card_ids()
        date_min = self.transactions["DATE"].min()
        date_max = self.transactions["DATE"].max()
        top_cards = self.top_suspicious_cards(top_n=top_n)
        top_routes = self.suspicious_routes(top_n=top_n)
        top_terminals = self.suspicious_terminals(top_n=top_n)
        top_carriers = self.carrier_summary(top_n=top_n)

        return {
            "files_total": len(self.input_sources),
            "source_files": [path.name for path in self.input_sources],
            "rows": int(len(self.transactions)),
            "cards_total": int(self.transactions["CARD"].nunique()),
            "regions_total": int(self.transactions["REGION"].nunique()),
            "suspicious_cards_total": int(len(suspicious_ids)),
            "suspicious_cards_share": len(suspicious_ids)
            / max(int(self.transactions["CARD"].nunique()), 1),
            "date_min": date_min.strftime("%d.%m.%Y"),
            "date_max": date_max.strftime("%d.%m.%Y"),
            "free_trip_share": float(self.transactions["is_free_trip"].mean()),
            "rules": self.rule_statistics(),
            "learned_rules": self.learned_rule_table(),
            "top_cards": top_cards,
            "top_routes": top_routes,
            "top_terminals": top_terminals,
            "top_carriers": top_carriers,
            "loader_warnings": [asdict(warning) for warning in self.loader.warnings],
        }

    def learned_rule_table(self) -> pd.DataFrame:
        rows = []
        for profile in self.region_rule_profiles.values():
            for learned_rule in profile.learned_rules:
                payload = learned_rule.to_dict()
                payload["region_sample_size"] = profile.sample_size
                payload["fallback_used"] = profile.fallback_used
                payload["fallback_reason"] = profile.fallback_reason
                rows.append(payload)
        if not rows:
            return pd.DataFrame()
        return pd.DataFrame(rows).sort_values(
            ["region", "code"], ascending=[True, True]
        ).reset_index(drop=True)

    @staticmethod
    def _route_reasons(row: pd.Series, thresholds: dict[str, float]) -> str:
        reasons = []
        if row.get("suspicious_share", 0) >= thresholds["suspicious_share"]:
            reasons.append(
                f"доля подозрительных транзакций выше хвоста маршрутов ({thresholds['suspicious_share']:.1%})"
            )
        if row.get("suspicious_cards", 0) >= thresholds["suspicious_cards"]:
            reasons.append(
                f"число подозрительных карт выше хвоста маршрутов ({thresholds['suspicious_cards']:.0f})"
            )
        if row.get("peak_tx_per_minute", 0) >= thresholds["peak_tx_per_minute"]:
            reasons.append(
                f"пиковый поток выше хвоста маршрутов ({thresholds['peak_tx_per_minute']:.0f}/мин)"
            )
        if row.get("free_trip_share", 0) >= thresholds["free_trip_share"]:
            reasons.append(
                f"доля бесплатных поездок выше хвоста маршрутов ({thresholds['free_trip_share']:.1%})"
            )
        return "; ".join(reasons) or "требует ручной проверки"

    @staticmethod
    def _terminal_reasons(row: pd.Series, thresholds: dict[str, float]) -> str:
        reasons = []
        if row.get("dominant_card_share", 0) >= thresholds["dominant_card_share"]:
            reasons.append(
                f"одна карта занимает долю выше хвоста терминалов ({thresholds['dominant_card_share']:.1%})"
            )
        if row.get("peak_tx_per_minute", 0) >= thresholds["peak_tx_per_minute"]:
            reasons.append(
                f"пиковый поток выше хвоста терминалов ({thresholds['peak_tx_per_minute']:.0f}/мин)"
            )
        if row.get("free_trip_share", 0) >= thresholds["free_trip_share"]:
            reasons.append(
                f"доля бесплатных поездок выше хвоста терминалов ({thresholds['free_trip_share']:.1%})"
            )
        if row.get("suspicious_share", 0) >= thresholds["suspicious_share"]:
            reasons.append(
                f"доля подозрительных карт выше хвоста терминалов ({thresholds['suspicious_share']:.1%})"
            )
        return "; ".join(reasons) or "требует ручной проверки"

    @staticmethod
    def _distribution_threshold(series: pd.Series, floor: float) -> float:
        numeric = pd.to_numeric(series, errors="coerce").dropna()
        if numeric.empty:
            return floor
        q75 = float(numeric.quantile(0.75))
        q95 = float(numeric.quantile(0.95))
        iqr = max(q75 - float(numeric.quantile(0.25)), 0.0)
        fence = q75 + 3.0 * iqr if iqr > 0 else q95
        return max(floor, min(q95, fence))


class BehaviorReportBuilder:
    def __init__(
        self,
        output_dir: str | Path,
        visualization_advisor: VisualizationAdvisor | None = None,
        title: str | None = None,
    ) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.visualization_advisor = visualization_advisor or VisualizationAdvisor()
        self.title = (
            title
            or "Анализ и обнаружение мошенничеств при оплате проезда в общественном транспорте"
        )

    def build(
        self,
        analyzer: "MishukovBehaviorAnalyzer",
        card_id: str,
        input_path: str,
        top_n: int = 10,
    ) -> dict[str, Any]:
        import matplotlib.pyplot as plt
        from matplotlib.backends.backend_pdf import PdfPages

        payload = analyzer.export_analysis(card_id)
        top_cards = analyzer.top_suspicious_cards(top_n=top_n)
        card_transactions = analyzer.get_card_transactions(card_id)

        pdf_path = self.output_dir / f"mishukov_antifraud_report_{card_id}.pdf"
        image_paths: list[str] = []

        figures = [
            (
                "overall_distribution.png",
                self.visualization_advisor.plot_daily_trip_distribution(
                    analyzer.transactions,
                    threshold=7,
                    title="Распределение поездок на карту в день по всей выборке",
                ),
            ),
            (
                f"card_{card_id}_hourly_activity.png",
                self.visualization_advisor.plot_card_hourly_activity(
                    card_transactions, card_id
                ),
            ),
            (
                f"card_{card_id}_route_timeline.png",
                self.visualization_advisor.plot_card_route_timeline(
                    card_transactions, card_id
                ),
            ),
            (
                f"card_{card_id}_profile_comparison.png",
                self.visualization_advisor.plot_profile_comparison(
                    analyzer.build_behavior_model_for_new_user(card_id),
                    analyzer.typical_reference,
                    analyzer.anomalous_reference,
                ),
            ),
            (
                "top_suspicious_cards.png",
                self.visualization_advisor.plot_top_suspicious_cards(top_cards),
            ),
        ]

        with PdfPages(pdf_path) as pdf:
            for figure in [
                self._cover_page(analyzer, card_id, input_path),
                self._summary_page(analyzer, payload, input_path),
            ]:
                pdf.savefig(figure, bbox_inches="tight")
                plt.close(figure)

            for image_name, figure in figures:
                image_path = self.output_dir / image_name
                figure.savefig(image_path, dpi=180, bbox_inches="tight")
                image_paths.append(str(image_path))
                pdf.savefig(figure, bbox_inches="tight")
                plt.close(figure)

            methodology = self._methodology_page(payload, top_cards)
            pdf.savefig(methodology, bbox_inches="tight")
            plt.close(methodology)

        return {
            "pdf_path": str(pdf_path),
            "image_paths": image_paths,
        }

    def _cover_page(
        self, analyzer: "MishukovBehaviorAnalyzer", card_id: str, input_path: str
    ) -> Any:
        import matplotlib.pyplot as plt

        self.visualization_advisor._set_style(plt)
        figure = plt.figure(figsize=(11.69, 8.27))
        axis = figure.add_axes([0, 0, 1, 1])
        axis.axis("off")
        figure.patch.set_facecolor("#1565D8")

        date_min = analyzer.transactions["DATE"].min().strftime("%d.%m.%Y")
        date_max = analyzer.transactions["DATE"].max().strftime("%d.%m.%Y")

        figure.text(
            0.06, 0.88, "Командный отчет", fontsize=18, color="white", weight="bold"
        )
        figure.text(
            0.06,
            0.70,
            fill(self.title, width=38),
            fontsize=28,
            color="white",
            weight="bold",
        )
        figure.text(
            0.06,
            0.42,
            fill(
                f"Источник данных: {Path(input_path).name}\n"
                f"Период данных: {date_min} - {date_max}\n"
                f"Карта в фокусе: {card_id}",
                width=42,
            ),
            fontsize=15,
            color="#EAF2FF",
        )
        figure.text(
            0.06,
            0.18,
            "Отчет автоматически собран из транзакционных данных и готов для обсуждения с командой.",
            fontsize=13,
            color="#D7E8FF",
        )
        figure.text(
            0.80,
            0.10,
            datetime.now().strftime("%d.%m.%Y %H:%M"),
            fontsize=12,
            color="#D7E8FF",
        )
        return figure

    def _summary_page(
        self,
        analyzer: "MishukovBehaviorAnalyzer",
        payload: dict[str, Any],
        input_path: str,
    ) -> Any:
        import matplotlib.pyplot as plt

        self.visualization_advisor._set_style(plt)
        figure = plt.figure(figsize=(11.69, 8.27))
        axis = figure.add_axes([0.05, 0.08, 0.90, 0.84])
        axis.axis("off")

        profile = payload["profile"]
        comparison = payload["comparison"]
        suspicious_cards = int(
            (analyzer.population_profiles["suspicious_rule_count"] > 0).sum()
        )
        total_cards = int(analyzer.transactions["CARD"].nunique())
        rows = int(len(analyzer.transactions))

        summary_lines = [
            f"Файл: {Path(input_path).name}",
            f"Строк транзакций: {rows}",
            f"Уникальных карт: {total_cards}",
            f"Карт с хотя бы одним правилом: {suspicious_cards}",
            f"Карта в фокусе: {profile['card_id']}",
            f"Уровень риска: {_humanize_risk(comparison['risk_level'])}",
            f"Ближе к профилю: {_humanize_profile_label(comparison['closer_to'])}",
        ]

        explanation = (
            "Что внутри этого отчета:\n"
            "1. Краткий управленческий вывод по выбранной карте.\n"
            "2. Графики по всей выборке и по конкретной карте.\n"
            "3. Сравнение с типовым и аномальным профилем.\n"
            "4. Таблица наиболее подозрительных карт.\n"
            "5. Пояснение, как интерпретировать метрики и флаги."
        )

        warnings = payload.get("loader_warnings") or []
        warning_text = "Предупреждения загрузки: " + (
            "; ".join(item["message"] for item in warnings)
            if warnings
            else "не обнаружены"
        )

        axis.text(
            0.0,
            0.95,
            "Сводка для команды",
            fontsize=22,
            weight="bold",
            color="#16324F",
            va="top",
        )
        axis.text(0.0, 0.82, "\n".join(summary_lines), fontsize=14, linespacing=1.6)
        axis.text(
            0.0,
            0.48,
            fill(comparison["conclusion"], width=95),
            fontsize=14,
            color="#16324F",
        )
        axis.text(0.0, 0.28, explanation, fontsize=13, linespacing=1.7, color="#274C77")
        axis.text(
            0.0, 0.08, fill(warning_text, width=105), fontsize=11.5, color="#516B88"
        )
        return figure

    def _methodology_page(
        self, payload: dict[str, Any], top_cards: pd.DataFrame
    ) -> Any:
        import matplotlib.pyplot as plt

        self.visualization_advisor._set_style(plt)
        figure = plt.figure(figsize=(11.69, 8.27))
        axis = figure.add_axes([0.05, 0.08, 0.90, 0.84])
        axis.axis("off")

        profile = payload["profile"]
        comparison = payload["comparison"]
        top_preview = top_cards.head(5)[
            ["card_id", "suspicious_rule_count", "flag_titles"]
        ].to_dict(orient="records")

        top_text = []
        for idx, row in enumerate(top_preview, start=1):
            top_text.append(
                f"{idx}. {row['card_id']} | правил: {int(row['suspicious_rule_count'])} | {row['flag_titles']}"
            )

        methodology = (
            "Как читать этот отчет:\n"
            "- Риск оценивается комбинацией правил аномалий и расстояния до типового/аномального профилей.\n"
            "- Самые важные сигналы: поездки > 7 в день, всплески за 5 минут, повторные валидации в минуту, "
            "слишком высокая почасовая активность и быстрые переключения маршрутов.\n"
            "- График распределения показывает, где заканчивается обычное поведение и начинается хвост аномалий.\n"
            "- Почасовой график и таймлайн помогают увидеть эксплуатацию карты в виде серийных оплат.\n"
            "- Блок сравнения профилей удобен для обсуждения гипотез с аналитиками и разработчиками."
        )

        next_steps = (
            "Рекомендуемые следующие шаги:\n"
            "1. Вынести правила в сервис скоринга и рассчитывать риск автоматически при загрузке новых транзакций.\n"
            "2. Добавить дашборд по картам, терминалам и маршрутам.\n"
            "3. Отдельно маркировать региональные льготы, чтобы не путать легальные бесплатные поездки с фродом.\n"
            "4. Для карт высокого риска готовить выгрузку маршрутов, терминалов и интервалов между поездками."
        )

        axis.text(
            0.0,
            0.95,
            "Методика и как использовать отчет",
            fontsize=22,
            weight="bold",
            va="top",
        )
        axis.text(0.0, 0.72, methodology, fontsize=13, linespacing=1.7, color="#274C77")
        axis.text(0.0, 0.38, next_steps, fontsize=13, linespacing=1.7, color="#274C77")
        axis.text(
            0.0, 0.18, "Топ-5 карт из текущего запуска:", fontsize=14, weight="bold"
        )
        axis.text(
            0.0,
            0.03,
            "\n".join(top_text),
            fontsize=11.5,
            linespacing=1.5,
            color="#16324F",
        )
        return figure


class DatasetFraudReportBuilder:
    def __init__(
        self,
        output_dir: str | Path,
        visualization_advisor: VisualizationAdvisor | None = None,
        title: str | None = None,
    ) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.visualization_advisor = visualization_advisor or VisualizationAdvisor()
        self.title = (
            title or "Выявление подозрительных операций по льготным транспортным картам"
        )

    def build(
        self,
        analyzer: "MishukovBehaviorAnalyzer",
        input_path: str,
        top_n: int = 10,
    ) -> dict[str, Any]:
        import matplotlib.pyplot as plt
        from matplotlib.backends.backend_pdf import PdfPages

        dataset = analyzer.dataset_summary(top_n=top_n)
        stem = self._safe_stem(Path(input_path).stem)
        global_thresholds = analyzer.model_builder.rule_engine.thresholds_for_region(
            FraudRuleEngine.GLOBAL_REGION
        )

        figures = {
            "overall_distribution": self.visualization_advisor.plot_daily_trip_distribution(
                analyzer.transactions,
                threshold=global_thresholds.max_trips_per_day,
                title="Распределение поездок на карту в день",
            ),
            "rule_counts": self.visualization_advisor.plot_rule_counts(
                dataset["rules"]
            ),
            "learned_thresholds": self.visualization_advisor.plot_learned_thresholds(
                dataset["learned_rules"]
            ),
            "top_suspicious_cards": self.visualization_advisor.plot_top_suspicious_cards(
                dataset["top_cards"]
            ),
            "top_suspicious_routes": self.visualization_advisor.plot_top_suspicious_routes(
                dataset["top_routes"]
            ),
            "top_suspicious_terminals": self.visualization_advisor.plot_top_suspicious_terminals(
                dataset["top_terminals"]
            ),
        }

        image_paths = {}
        for key, figure in figures.items():
            image_path = self.output_dir / f"{stem}_{key}.png"
            figure.savefig(image_path, dpi=180, bbox_inches="tight")
            image_paths[key] = str(image_path)

        detailed_pdf = self.output_dir / f"{stem}_fraud_report_detailed.pdf"
        summary_pdf = self.output_dir / f"{stem}_fraud_report_summary.pdf"
        learned_rules_csv = self.output_dir / f"{stem}_learned_region_rules.csv"
        top_cards_csv = self.output_dir / f"{stem}_top_suspicious_cards.csv"
        top_routes_csv = self.output_dir / f"{stem}_top_suspicious_routes.csv"
        top_terminals_csv = self.output_dir / f"{stem}_top_suspicious_terminals.csv"
        engine_json = self.output_dir / f"{stem}_engine_summary.json"

        dataset["learned_rules"].to_csv(learned_rules_csv, index=False, encoding="utf-8-sig")
        dataset["top_cards"].to_csv(top_cards_csv, index=False, encoding="utf-8-sig")
        dataset["top_routes"].to_csv(top_routes_csv, index=False, encoding="utf-8-sig")
        dataset["top_terminals"].to_csv(
            top_terminals_csv, index=False, encoding="utf-8-sig"
        )
        engine_payload = {
            "files_total": dataset["files_total"],
            "source_files": dataset["source_files"],
            "rows": dataset["rows"],
            "cards_total": dataset["cards_total"],
            "regions_total": dataset["regions_total"],
            "suspicious_cards_total": dataset["suspicious_cards_total"],
            "suspicious_cards_share": dataset["suspicious_cards_share"],
            "date_min": dataset["date_min"],
            "date_max": dataset["date_max"],
            "loader_warnings": dataset["loader_warnings"],
            "learned_rules": dataset["learned_rules"].to_dict(orient="records"),
            "rule_hits": dataset["rules"].to_dict(orient="records"),
            "top_cards": dataset["top_cards"].to_dict(orient="records"),
            "top_routes": dataset["top_routes"].to_dict(orient="records"),
            "top_terminals": dataset["top_terminals"].to_dict(orient="records"),
        }
        engine_json.write_text(
            json.dumps(engine_payload, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )

        with PdfPages(detailed_pdf) as pdf:
            for page in self._build_detailed_pages(dataset, input_path):
                pdf.savefig(page, bbox_inches="tight")
                plt.close(page)
            for figure in figures.values():
                pdf.savefig(figure, bbox_inches="tight")
            appendix = self._appendix_page(dataset)
            pdf.savefig(appendix, bbox_inches="tight")
            plt.close(appendix)

        with PdfPages(summary_pdf) as pdf:
            for page in self._build_summary_pages(dataset, input_path):
                pdf.savefig(page, bbox_inches="tight")
                plt.close(page)
            for key in ["top_suspicious_cards", "top_suspicious_routes"]:
                pdf.savefig(figures[key], bbox_inches="tight")

        for figure in figures.values():
            plt.close(figure)

        return {
            "detailed_pdf_path": str(detailed_pdf),
            "summary_pdf_path": str(summary_pdf),
            "image_paths": list(image_paths.values()),
            "data_paths": [
                str(learned_rules_csv),
                str(top_cards_csv),
                str(top_routes_csv),
                str(top_terminals_csv),
                str(engine_json),
            ],
        }

    @staticmethod
    def _safe_stem(value: str) -> str:
        return (
            "".join(char if char.isalnum() else "_" for char in value).strip("_")
            or "dataset"
        )

    def _build_detailed_pages(
        self, dataset: dict[str, Any], input_path: str
    ) -> list[Any]:
        return [
            self._cover_page(input_path, dataset, dry=False),
            self._key_findings_page(dataset, dry=False),
            self._rules_page(dataset["rules"]),
            self._adaptive_thresholds_page(dataset["learned_rules"]),
            self._zones_page(dataset),
            self._methodology_page(dataset),
        ]

    def _build_summary_pages(
        self, dataset: dict[str, Any], input_path: str
    ) -> list[Any]:
        return [
            self._cover_page(input_path, dataset, dry=True),
            self._key_findings_page(dataset, dry=True),
        ]

    def _cover_page(self, input_path: str, dataset: dict[str, Any], dry: bool) -> Any:
        import matplotlib.pyplot as plt

        self.visualization_advisor._set_style(plt)
        figure = plt.figure(figsize=(11.69, 8.27))
        axis = figure.add_axes([0, 0, 1, 1])
        axis.axis("off")
        figure.patch.set_facecolor("#1565D8")

        subtitle = "Итоговый сухой отчет" if dry else "Подробный аналитический отчет"
        figure.text(0.06, 0.86, subtitle, fontsize=18, color="white", weight="bold")
        figure.text(
            0.06,
            0.68,
            fill(self.title, width=38),
            fontsize=28,
            color="white",
            weight="bold",
        )
        figure.text(
            0.06,
            0.42,
            fill(
                f"Источник данных: {Path(input_path).name}\n"
                f"Период данных: {dataset['date_min']} - {dataset['date_max']}\n"
                f"Уникальных карт: {dataset['cards_total']}\n"
                f"Подозрительных карт: {dataset['suspicious_cards_total']}",
                width=42,
            ),
            fontsize=15,
            color="#EAF2FF",
        )
        figure.text(
            0.06,
            0.18,
            "Отчет сформирован автоматически по всему входному файлу и предназначен для работы команды.",
            fontsize=13,
            color="#D7E8FF",
        )
        figure.text(
            0.80,
            0.10,
            datetime.now().strftime("%d.%m.%Y %H:%M"),
            fontsize=12,
            color="#D7E8FF",
        )
        return figure

    def _key_findings_page(self, dataset: dict[str, Any], dry: bool) -> Any:
        summary_lines = [
            f"Файлов в анализе: {dataset['files_total']}",
            f"Строк транзакций: {dataset['rows']}",
            f"Уникальных карт: {dataset['cards_total']}",
            f"Регионов в данных: {dataset['regions_total']}",
            f"Подозрительных карт: {dataset['suspicious_cards_total']} ({dataset['suspicious_cards_share']:.1%})",
            f"Доля бесплатных поездок: {dataset['free_trip_share']:.1%}",
        ]

        top_card = dataset["top_cards"].iloc[0]
        top_route = dataset["top_routes"].iloc[0]
        top_terminal = dataset["top_terminals"].iloc[0]

        if dry:
            blocks = [
                "Главный вывод: в файле есть выраженный хвост карт с аномально высокой активностью. "
                "Такие карты требуют приоритетной проверки.",
                f"Самая подозрительная карта: {top_card['card_id']} | регион: {top_card['region']} | правил: {int(top_card['suspicious_rule_count'])} | "
                f"максимум поездок за день: {int(top_card['max_trips_per_day'])}.",
                f"Маршрут, требующий внимания: {top_route['ROUTE_NUM']} | подозрительных транзакций: {int(top_route['suspicious_tx'])} | "
                f"основной перевозчик: {top_route['main_carrier']}.",
                f"Терминал, требующий внимания: {top_terminal['TRM_ID']} | риск-скор: {top_terminal['risk_score']:.1f} | "
                f"причины: {top_terminal['reasons']}.",
            ]
            title = "Итоговый сухой вывод"
        else:
            blocks = [
                "Что важно команде: отчет анализирует весь входной файл целиком, а не одну карту. "
                "Основной фокус сделан на списке подозрительных карт, правилах отбора, подозрительных маршрутах и терминалах.",
                "Пороги правил обучены по данным: для каждого региона движок смотрит распределение поведения карт и подбирает границу хвоста. "
                "Если регион маленький, применяется общий профиль, чтобы не строить вывод на слишком малой выборке.",
                f"Карта-лидер по риску: {top_card['card_id']} | регион: {top_card['region']} | правил: {int(top_card['suspicious_rule_count'])} | "
                f"день: {int(top_card['max_trips_per_day'])} | 5 минут: {int(top_card['max_trips_in_five_minutes'])} | "
                f"час: {int(top_card['max_trips_per_hour'])}.",
                f"Маршрут-лидер по риску: {top_route['ROUTE_NUM']} | подозрительных транзакций: {int(top_route['suspicious_tx'])} | "
                f"доля: {top_route['suspicious_share']:.1%} | перевозчик: {top_route['main_carrier']}.",
                f"Терминал-лидер по риску: {top_terminal['TRM_ID']} | риск-скор: {top_terminal['risk_score']:.1f} | "
                f"пиковый поток в минуту: {int(top_terminal['peak_tx_per_minute'])}.",
                "Ограничение данных: поле VEHICLE в этом файле пустое, поэтому отдельный анализ водителей невозможен. "
                "Вместо этого отчет оценивает маршруты, перевозчиков и терминалы как косвенные точки риска.",
            ]
            title = "Ключевые выводы для команды"

        return self._text_page(title=title, summary_lines=summary_lines, blocks=blocks)

    def _rules_page(self, rule_stats: pd.DataFrame) -> Any:
        blocks = []
        for _, row in rule_stats.iterrows():
            blocks.append(
                f"{row['title']}\nПорог: {row['threshold']}\n"
                f"Зачем это правило: {row['description']}\n"
                f"Сколько карт сработало: {int(row['cards_hit'])} ({row['share_of_cards']:.1%})."
            )
        return self._text_page(
            title="Правила отбора подозрительных карт",
            summary_lines=[],
            blocks=blocks,
            block_fontsize=11.2,
        )

    def _adaptive_thresholds_page(self, learned_rules: pd.DataFrame) -> Any:
        if learned_rules.empty:
            return self._text_page(
                title="Как были определены пороги",
                summary_lines=[],
                blocks=["Пороговые значения не рассчитаны: во входных данных нет профилей карт."],
            )

        selected_metrics = [
            "max_trips_per_day",
            "max_trips_in_five_minutes",
            "max_trips_per_hour",
            "max_routes_in_ten_minutes",
        ]
        frame = learned_rules.loc[
            learned_rules["metric"].isin(selected_metrics)
            & learned_rules["region"].ne(FraudRuleEngine.GLOBAL_REGION)
        ].copy()
        if frame.empty:
            frame = learned_rules.loc[
                learned_rules["metric"].isin(selected_metrics)
            ].copy()

        top_regions = (
            frame.groupby("region")["region_sample_size"]
            .max()
            .sort_values(ascending=False)
            .head(6)
            .index
        )
        frame = frame.loc[frame["region"].isin(top_regions)]

        lines = []
        for region, region_frame in frame.groupby("region", sort=False):
            parts = []
            for _, row in region_frame.iterrows():
                parts.append(
                    f"{row['title']}: {row['operator']} {_format_number(row['value'])} ({row['baseline']})"
                )
            lines.append(
                f"Регион {region}, карт в расчете: {int(region_frame['region_sample_size'].max())}\n"
                + "\n".join(parts)
            )

        blocks = [
            "Как движок сам выбирает значения: сначала строится профиль каждой карты, затем внутри каждого региона считается медиана, верхний квартиль, 98-й процентиль и робастная граница IQR. "
            "Порог ставится в хвосте распределения, чтобы отделять массовое нормальное поведение от редких экстремальных сценариев.",
            "Почему это нужно: в разных регионах могут отличаться маршруты, плотность поездок, расписание, доля льготных поездок и структура терминалов. "
            "Один общий ручной порог может завышать риск в активном регионе и пропускать риск в спокойном регионе.",
            "Конкретные значения по крупнейшим регионам:\n" + "\n\n".join(lines),
        ]
        return self._text_page(
            title="Как были определены региональные пороги",
            summary_lines=[],
            blocks=blocks,
            block_fontsize=9.5,
        )

    def _zones_page(self, dataset: dict[str, Any]) -> Any:
        top_routes = dataset["top_routes"].head(5).to_dict(orient="records")
        top_terminals = dataset["top_terminals"].head(5).to_dict(orient="records")
        top_carriers = dataset["top_carriers"].head(5).to_dict(orient="records")

        route_lines = [
            f"{idx}. Маршрут {row['ROUTE_NUM']} | подозрительных транзакций: {int(row['suspicious_tx'])} | "
            f"доля: {row['suspicious_share']:.1%} | причины: {row['reasons']}"
            for idx, row in enumerate(top_routes, start=1)
        ]
        terminal_lines = [
            f"{idx}. Терминал {row['TRM_ID']} | риск-скор: {row['risk_score']:.1f} | причины: {row['reasons']}"
            for idx, row in enumerate(top_terminals, start=1)
        ]
        carrier_lines = [
            f"{idx}. {row['TRC_NAME']} | подозрительных транзакций: {int(row['suspicious_tx'])} | доля: {row['suspicious_share']:.1%}"
            for idx, row in enumerate(top_carriers, start=1)
        ]

        blocks = [
            "Подозрительные маршруты:\n" + "\n".join(route_lines),
            "Подозрительные терминалы:\n" + "\n".join(terminal_lines),
            "Перевозчики, где чаще встречаются подозрительные транзакции:\n"
            + "\n".join(carrier_lines),
        ]

        return self._text_page(
            title="Где смотреть признаки фрода",
            summary_lines=[],
            blocks=blocks,
            block_fontsize=11.0,
        )

    def _methodology_page(self, dataset: dict[str, Any]) -> Any:
        blocks = [
            "Как читать этот отчет:\n"
            "1. Если карта попала под несколько правил, ее нужно проверять в первую очередь.\n"
            "2. Маршруты с высокой долей подозрительных транзакций могут указывать на устойчивую схему злоупотребления.\n"
            "3. Терминалы с доминированием одной карты или аномальным потоком в минуту требуют отдельной проверки.",
            "Какие сценарии покрывает отчет:\n"
            "- карта используется слишком часто для своего региона;\n"
            "- карта валидируется сериями за короткий интервал;\n"
            "- карта быстро переключается между маршрутами;\n"
            "- терминал или маршрут собирают слишком много операций от подозрительных карт;\n"
            "- региональные пороги объясняют, почему карта считается подозрительной именно в контексте своего региона.",
            "Что отчет не может доказать напрямую:\n"
            "- кто именно был водителем;\n"
            "- брал ли кто-то оплату мимо кассы.\n"
            "Но если на одном маршруте или терминале регулярно концентрируются подозрительные карты, это повод для ручной проверки команды.",
        ]
        return self._text_page(
            title="Методика и ограничения",
            summary_lines=[],
            blocks=blocks,
            block_fontsize=11.3,
        )

    def _appendix_page(self, dataset: dict[str, Any]) -> Any:
        top_cards = dataset["top_cards"].head(10).to_dict(orient="records")
        lines = [
            f"{idx}. {row['card_id']} | регион: {row['region']} | правил: {int(row['suspicious_rule_count'])} | день: {int(row['max_trips_per_day'])} | "
            f"5 минут: {int(row['max_trips_in_five_minutes'])} | час: {int(row['max_trips_per_hour'])} | флаги: {row['flag_titles']}"
            for idx, row in enumerate(top_cards, start=1)
        ]
        return self._text_page(
            title="Приложение: топ-10 подозрительных карт",
            summary_lines=[],
            blocks=["\n".join(lines)],
            block_fontsize=10.6,
        )

    def _text_page(
        self,
        title: str,
        summary_lines: list[str],
        blocks: list[str],
        block_fontsize: float = 12.2,
    ) -> Any:
        import matplotlib.pyplot as plt

        self.visualization_advisor._set_style(plt)
        figure = plt.figure(figsize=(11.69, 8.27))
        axis = figure.add_axes([0.05, 0.06, 0.90, 0.88])
        axis.axis("off")

        y = 0.97
        axis.text(0.0, y, title, fontsize=22, weight="bold", va="top", color="#16324F")
        y -= 0.10

        if summary_lines:
            summary_text = "\n".join(summary_lines)
            axis.text(
                0.0,
                y,
                summary_text,
                fontsize=13.5,
                va="top",
                linespacing=1.6,
                color="#274C77",
            )
            y -= 0.05 + summary_text.count("\n") * 0.045

        for block in blocks:
            wrapped = "\n".join(fill(line, width=108) for line in block.splitlines())
            axis.text(
                0.0,
                y,
                wrapped,
                fontsize=block_fontsize,
                va="top",
                linespacing=1.55,
                color="#16324F",
            )
            y -= 0.045 * max(wrapped.count("\n") + 1, 1) + 0.04

        return figure


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Mishukov antifraud behavior analyzer")
    parser.add_argument(
        "--input",
        help="Path to one CSV/Excel/ZIP transaction file, a folder with reports, or comma-separated files",
    )
    parser.add_argument("--card", help="Card ID to analyze")
    parser.add_argument(
        "--top",
        type=int,
        default=10,
        help="How many suspicious cards to print",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print raw JSON instead of a readable console report",
    )
    parser.add_argument(
        "--output-dir",
        help="Where to save PNG charts and the final PDF report. Defaults to Desktop/mishukov_outputs",
    )
    parser.add_argument(
        "--no-report",
        action="store_true",
        help="Skip generation of PNG charts and PDF report",
    )
    return parser


def _expand_path_from_env(raw_value: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(raw_value.strip('"'))))


def pick_desktop_dir() -> Path:
    env_candidate = os.environ.get("XDG_DESKTOP_DIR")
    candidates: list[Path] = []
    if env_candidate:
        candidates.append(_expand_path_from_env(env_candidate))

    home_dir = Path.home()
    for name in DESKTOP_DIR_CANDIDATES:
        candidates.append(home_dir / name)
        candidates.append(home_dir / "OneDrive" / name)

    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            return candidate

    return home_dir / "Desktop"


def _default_input_search_dirs() -> list[Path]:
    directories = [
        Path.cwd(),
        Path(__file__).resolve().parent,
        Path.home() / "Downloads",
        pick_desktop_dir(),
    ]
    unique_directories: list[Path] = []
    seen: set[Path] = set()
    for directory in directories:
        resolved = directory.expanduser()
        if resolved in seen:
            continue
        seen.add(resolved)
        unique_directories.append(resolved)
    return unique_directories


def pick_default_input_path() -> str:
    discovered_files: list[Path] = []
    seen: set[Path] = set()

    for directory in _default_input_search_dirs():
        if not directory.exists() or not directory.is_dir():
            continue
        for pattern in DEFAULT_INPUT_GLOB_PATTERNS:
            for candidate in directory.glob(pattern):
                if not candidate.is_file():
                    continue
                resolved = candidate.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                discovered_files.append(resolved)

    if discovered_files:
        latest_file = max(discovered_files, key=lambda path: path.stat().st_mtime)
        return str(latest_file)
    return ""


def pick_default_card_id() -> str:
    return DEFAULT_CARD_CANDIDATES[0]


def pick_default_output_dir() -> Path:
    return pick_desktop_dir() / "mishukov_outputs"


def _format_number(value: Any) -> str:
    if value is None:
        return "нет данных"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.3f}".rstrip("0").rstrip(".")
    return str(value)


def _humanize_risk(value: str) -> str:
    mapping = {
        "high": "высокий",
        "medium": "средний",
        "low": "низкий",
    }
    return mapping.get(value, value)


def _humanize_profile_label(value: str) -> str:
    mapping = {
        "typical": "типовому",
        "anomalous": "аномальному",
    }
    return mapping.get(value, value)


def print_readable_report(
    payload: dict[str, Any],
    top_cards: pd.DataFrame,
    artifacts: dict[str, Any] | None = None,
) -> None:
    profile = payload["profile"]
    comparison = payload["comparison"]

    print("Результат анализа карты")
    print(f"Карта: {profile['card_id']}")
    print(f"Риск: {_humanize_risk(comparison['risk_level'])}")
    print(f"Ближе к профилю: {_humanize_profile_label(comparison['closer_to'])}")
    print(f"Вывод: {comparison['conclusion']}")
    print()

    print("Ключевые метрики")
    print(f"- Всего поездок: {_format_number(profile['total_trips'])}")
    print(f"- Активных дней: {_format_number(profile['active_days'])}")
    print(f"- Среднее поездок в день: {_format_number(profile['avg_trips_per_day'])}")
    print(f"- Максимум поездок в день: {_format_number(profile['max_trips_per_day'])}")
    print(f"- Уникальных маршрутов: {_format_number(profile['unique_routes'])}")
    print(f"- Пик за 5 минут: {_format_number(profile['max_trips_in_five_minutes'])}")
    print(f"- Пик за минуту: {_format_number(profile['max_trips_per_minute'])}")
    print(f"- Пик за час: {_format_number(profile['max_trips_per_hour'])}")
    print(
        f"- Минимальный интервал, сек: {_format_number(profile['min_interval_seconds'])}"
    )
    print()

    print("Сработавшие правила")
    if comparison["rule_flags"]:
        for index, flag in enumerate(comparison["rule_flags"], start=1):
            print(
                f"{index}. {flag['title']} | значение: {flag['value']} | порог: {flag['threshold']}"
            )
    else:
        print("Нарушений по правилам не найдено.")
    print()

    print("Самые сильные отклонения от типового профиля")
    for index, item in enumerate(comparison["strongest_deviations"], start=1):
        print(f"{index}. {item}")
    print()

    print("Рекомендации по визуализации")
    for index, item in enumerate(payload["visualization_suggestions"], start=1):
        print(f"{index}. {item}")
    print()

    print("Топ подозрительных карт")
    display_columns = [
        "card_id",
        "suspicious_rule_count",
        "max_trips_per_day",
        "max_trips_in_five_minutes",
        "max_trips_per_hour",
        "max_trips_per_minute",
        "flag_titles",
    ]

    top_cards = top_cards.loc[:, display_columns].fillna("")
    for index, row in enumerate(top_cards.to_dict(orient="records"), start=1):
        print(
            f"{index}. {row['card_id']} | правил: {row['suspicious_rule_count']} | "
            f"день: {_format_number(row['max_trips_per_day'])} | "
            f"5 мин: {_format_number(row['max_trips_in_five_minutes'])} | "
            f"час: {_format_number(row['max_trips_per_hour'])} | "
            f"мин: {_format_number(row['max_trips_per_minute'])}"
        )
        print(f"   Флаги: {row['flag_titles'] or 'нет'}")

    if artifacts:
        print()
        print("Сохраненные файлы")
        print(f"- PDF-отчет: {artifacts['pdf_path']}")
        for image_path in artifacts.get("image_paths", []):
            print(f"- График: {image_path}")


def print_dataset_console_summary(
    dataset: dict[str, Any], artifacts: dict[str, Any] | None = None
) -> None:
    top_card = dataset["top_cards"].iloc[0]
    top_route = dataset["top_routes"].iloc[0]
    top_terminal = dataset["top_terminals"].iloc[0]

    print("Результат анализа файла")
    print(f"Период: {dataset['date_min']} - {dataset['date_max']}")
    print(f"Строк транзакций: {dataset['rows']}")
    print(f"Уникальных карт: {dataset['cards_total']}")
    print(
        f"Подозрительных карт: {dataset['suspicious_cards_total']} ({dataset['suspicious_cards_share']:.1%})"
    )
    if dataset.get("loader_warnings"):
        print()
        print("Предупреждения по качеству данных")
        for warning in dataset["loader_warnings"]:
            print(f"- {warning['message']}")
    print()

    print("Главные выводы")
    print(
        f"1. Карта-лидер риска: {top_card['card_id']} | регион: {top_card['region']} | правил: {int(top_card['suspicious_rule_count'])} | "
        f"максимум поездок за день: {int(top_card['max_trips_per_day'])}."
    )
    print(
        f"2. Маршрут-лидер риска: {top_route['ROUTE_NUM']} | подозрительных транзакций: {int(top_route['suspicious_tx'])} | "
        f"основной перевозчик: {top_route['main_carrier']}."
    )
    print(
        f"3. Терминал-лидер риска: {top_terminal['TRM_ID']} | риск-скор: {top_terminal['risk_score']:.1f} | "
        f"причины: {top_terminal['reasons']}."
    )
    print()

    print("Правила отбора")
    for _, row in dataset["rules"].iterrows():
        print(
            f"- {row['title']} | порог: {row['threshold']} | карт: {int(row['cards_hit'])} ({row['share_of_cards']:.1%})"
        )
    print()

    print("Топ подозрительных карт")
    for idx, row in enumerate(
        dataset["top_cards"].head(10).to_dict(orient="records"), start=1
    ):
        print(
            f"{idx}. {row['card_id']} | регион: {row['region']} | правил: {int(row['suspicious_rule_count'])} | "
            f"день: {int(row['max_trips_per_day'])} | 5 минут: {int(row['max_trips_in_five_minutes'])} | "
            f"час: {int(row['max_trips_per_hour'])}"
        )
        print(f"   Флаги: {row['flag_titles']}")

    if artifacts:
        print()
        print("Сохраненные файлы")
        print(f"- Подробный PDF: {artifacts['detailed_pdf_path']}")
        print(f"- Итоговый PDF: {artifacts['summary_pdf_path']}")
        for image_path in artifacts.get("image_paths", []):
            print(f"- График: {image_path}")
        for data_path in artifacts.get("data_paths", []):
            print(f"- Данные для дашборда: {data_path}")


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()

    default_input_path = pick_default_input_path()

    if args.input:
        input_path = args.input.strip()
    else:
        prompt = "Введите путь к файлу, папке или списку файлов транзакций (.csv/.xlsx/.xls/.xlsm/.xlsb/.zip)"
        if default_input_path:
            prompt += f" [Enter = {default_input_path}]"
        prompt += ": "
        input_path = input(prompt).strip() or default_input_path

    if not input_path:
        raise ValueError("Путь к файлу не указан.")

    print("\nАнализ запущен. На большом файле расчет может занять до минуты...\n", flush=True)

    analyzer = MishukovBehaviorAnalyzer().fit(input_path)
    print("Профили карт и региональные пороги рассчитаны.\n", flush=True)
    dataset = analyzer.dataset_summary(top_n=args.top)
    artifacts = None

    if not args.no_report:
        print("Формирую графики, PDF и выгрузки для дашборда...\n", flush=True)
        output_dir = (
            Path(args.output_dir).expanduser()
            if args.output_dir
            else pick_default_output_dir()
        )
        report_builder = DatasetFraudReportBuilder(output_dir=output_dir)
        artifacts = report_builder.build(analyzer, input_path, top_n=args.top)

    if args.json:
        serializable_dataset = {
            "files_total": dataset["files_total"],
            "source_files": dataset["source_files"],
            "rows": dataset["rows"],
            "cards_total": dataset["cards_total"],
            "regions_total": dataset["regions_total"],
            "suspicious_cards_total": dataset["suspicious_cards_total"],
            "suspicious_cards_share": dataset["suspicious_cards_share"],
            "date_min": dataset["date_min"],
            "date_max": dataset["date_max"],
            "free_trip_share": dataset["free_trip_share"],
            "loader_warnings": dataset["loader_warnings"],
            "rules": dataset["rules"].to_dict(orient="records"),
            "learned_rules": dataset["learned_rules"].to_dict(orient="records"),
            "top_cards": dataset["top_cards"].to_dict(orient="records"),
            "top_routes": dataset["top_routes"].to_dict(orient="records"),
            "top_terminals": dataset["top_terminals"].to_dict(orient="records"),
            "top_carriers": dataset["top_carriers"].to_dict(orient="records"),
        }
        print(json.dumps(serializable_dataset, ensure_ascii=False, indent=2))
        if artifacts:
            print()
            print(json.dumps(artifacts, ensure_ascii=False, indent=2))
    else:
        print_dataset_console_summary(dataset, artifacts=artifacts)


if __name__ == "__main__":
    main()

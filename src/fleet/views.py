from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

import pandas as pd
from django.conf import settings
from django.shortcuts import redirect, render

from mishukov_behavior_oop import (
    DatasetFraudReportBuilder,
    MishukovBehaviorAnalyzer,
    SUPPORTED_INPUT_SUFFIXES,
)


def bad_url_redirect(request, *args, **kwargs):
    return redirect("index")


def index(request):
    context = {
        "supported_formats": ", ".join(sorted(SUPPORTED_INPUT_SUFFIXES)),
        "default_rules": _default_rules(),
    }

    if request.method != "POST":
        return render(request, "fleet/index.html", context)

    uploaded_files = request.FILES.getlist("reports")
    if not uploaded_files:
        context["error"] = "Загрузите хотя бы один файл отчета."
        return render(request, "fleet/index.html", context)

    if len(uploaded_files) > 31:
        context["error"] = "За один запуск можно загрузить максимум 31 файл."
        return render(request, "fleet/index.html", context)

    unsupported = [
        uploaded.name
        for uploaded in uploaded_files
        if Path(uploaded.name).suffix.lower() not in SUPPORTED_INPUT_SUFFIXES
    ]
    if unsupported:
        context["error"] = (
            "Неподдерживаемый формат: "
            + ", ".join(unsupported)
            + ". Загрузите CSV/TXT, Excel или ZIP."
        )
        return render(request, "fleet/index.html", context)

    run_id = uuid.uuid4().hex[:12]
    run_dir = Path(settings.MEDIA_ROOT) / "analysis_runs" / run_id
    upload_dir = run_dir / "uploads"
    output_dir = run_dir / "outputs"
    upload_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    saved_paths = []
    for uploaded in uploaded_files:
        target = upload_dir / Path(uploaded.name).name
        with target.open("wb") as handle:
            for chunk in uploaded.chunks():
                handle.write(chunk)
        saved_paths.append(target)

    try:
        analyzer = MishukovBehaviorAnalyzer().fit(saved_paths)
        dataset = analyzer.dataset_summary(top_n=10)
        source_label = (
            saved_paths[0].name
            if len(saved_paths) == 1
            else f"combined_{len(saved_paths)}_reports"
        )
        artifacts = DatasetFraudReportBuilder(output_dir=output_dir).build(
            analyzer, source_label, top_n=10
        )
    except Exception as error:  # pragma: no cover - surfaced to analyst UI.
        context["error"] = f"Не удалось выполнить анализ: {error}"
        return render(request, "fleet/index.html", context)

    context.update(
        {
            "result": _build_dashboard_context(
                dataset=dataset,
                artifacts=artifacts,
                uploaded_names=[path.name for path in saved_paths],
            )
        }
    )
    return render(request, "fleet/index.html", context)


def _build_dashboard_context(
    dataset: dict[str, Any], artifacts: dict[str, Any], uploaded_names: list[str]
) -> dict[str, Any]:
    suspicious_share = float(dataset["suspicious_cards_share"])
    risk_label = "Высокий" if suspicious_share >= 0.05 else "Средний"
    if suspicious_share < 0.02:
        risk_label = "Низкий"

    image_map = _artifact_map(artifacts.get("image_paths", []))
    data_files = _artifact_links(artifacts.get("data_paths", []))
    reports = _artifact_links(
        [artifacts.get("detailed_pdf_path"), artifacts.get("summary_pdf_path")]
    )

    top_cards = _records(dataset["top_cards"], limit=10)
    top_routes = _records(dataset["top_routes"], limit=10)
    top_terminals = _records(dataset["top_terminals"], limit=10)
    rules = _records(dataset["rules"], limit=10)
    learned_rules = _records(dataset["learned_rules"], limit=14)
    chart_data = _chart_data(
        top_cards=top_cards,
        top_routes=top_routes,
        top_terminals=top_terminals,
        rules=rules,
        learned_rules=learned_rules,
    )

    return {
        "uploaded_names": uploaded_names,
        "file_label": ", ".join(uploaded_names[:2])
        + (" ..." if len(uploaded_names) > 2 else ""),
        "period": f"{dataset['date_min']} - {dataset['date_max']}",
        "files_total": dataset["files_total"],
        "regions_total": dataset["regions_total"],
        "rows": _format_int(dataset["rows"]),
        "cards_total": _format_int(dataset["cards_total"]),
        "suspicious_cards_total": _format_int(dataset["suspicious_cards_total"]),
        "suspicious_cards_share": _format_percent(suspicious_share),
        "free_trip_share": _format_percent(dataset["free_trip_share"]),
        "risk_label": risk_label,
        "risk_class": risk_label.lower(),
        "rules_total": len(rules),
        "warnings": dataset.get("loader_warnings", []),
        "top_cards": [_card_row(row) for row in top_cards],
        "top_routes": [_route_row(row) for row in top_routes],
        "top_terminals": [_terminal_row(row) for row in top_terminals],
        "rules": [_rule_row(row) for row in rules],
        "learned_rules": [_learned_rule_row(row) for row in learned_rules],
        "chart_data": chart_data,
        "charts": image_map,
        "reports": reports,
        "data_files": data_files,
    }


def _chart_data(
    top_cards: list[dict[str, Any]],
    top_routes: list[dict[str, Any]],
    top_terminals: list[dict[str, Any]],
    rules: list[dict[str, Any]],
    learned_rules: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    return {
        "cards": [
            {
                "label": _short_id(row.get("card_id", "")),
                "fullLabel": str(row.get("card_id", "")),
                "region": str(row.get("region", "unknown")),
                "maxDay": _number(row.get("max_trips_per_day", 0)),
                "rules": _number(row.get("suspicious_rule_count", 0)),
                "fiveMin": _number(row.get("max_trips_in_five_minutes", 0)),
                "hour": _number(row.get("max_trips_per_hour", 0)),
                "minute": _number(row.get("max_trips_per_minute", 0)),
            }
            for row in top_cards
        ],
        "routes": [
            {
                "label": f"Маршрут {row.get('ROUTE_NUM', '')}",
                "fullLabel": f"Маршрут {row.get('ROUTE_NUM', '')}",
                "suspiciousTx": _number(row.get("suspicious_tx", 0)),
                "totalTx": _number(row.get("total_tx", 0)),
                "share": _number(row.get("suspicious_share", 0)) * 100,
                "carrier": str(row.get("main_carrier", "")),
                "reasons": str(row.get("reasons", "")),
            }
            for row in top_routes
        ],
        "terminals": [
            {
                "label": str(row.get("TRM_ID", "")),
                "fullLabel": str(row.get("TRM_ID", "")),
                "riskScore": _number(row.get("risk_score", 0)),
                "suspiciousTx": _number(row.get("suspicious_tx", 0)),
                "peak": _number(row.get("peak_tx_per_minute", 0)),
                "reasons": str(row.get("reasons", "")),
            }
            for row in top_terminals
        ],
        "rules": [
            {
                "label": str(row.get("title", "")),
                "fullLabel": str(row.get("title", "")),
                "cardsHit": _number(row.get("cards_hit", 0)),
                "share": _number(row.get("share_of_cards", 0)) * 100,
                "threshold": str(row.get("threshold", "")),
            }
            for row in rules
        ],
        "thresholds": [
            {
                "label": f"{row.get('region', '')}: {row.get('title', '')}",
                "fullLabel": f"{row.get('region', '')}: {row.get('title', '')}",
                "value": _number(row.get("value", 0)),
                "metric": str(row.get("metric", "")),
                "method": str(row.get("method", "")),
                "humanThreshold": _human_threshold(row),
                "humanBaseline": _human_baseline(row.get("baseline", ""), row.get("metric", "")),
            }
            for row in learned_rules
            if row.get("metric")
            in {
                "max_trips_per_day",
                "max_trips_in_five_minutes",
                "max_trips_per_hour",
                "max_routes_in_ten_minutes",
            }
        ],
    }


def _artifact_map(paths: list[str]) -> dict[str, dict[str, str]]:
    result = {}
    titles = {
        "overall_distribution": "Распределение поездок на карту",
        "rule_counts": "Срабатывания правил",
        "learned_thresholds": "Региональные пороги",
        "top_suspicious_cards": "Топ подозрительных карт",
        "top_suspicious_routes": "Подозрительные маршруты",
        "top_suspicious_terminals": "Терминалы на проверку",
    }
    for path in paths:
        file_path = Path(path)
        key = next((item for item in titles if item in file_path.stem), file_path.stem)
        result[key] = {
            "title": titles.get(key, file_path.stem),
            "url": _media_url(file_path),
        }
    return result


def _artifact_links(paths: list[str | None]) -> list[dict[str, str]]:
    links = []
    for path in paths:
        if not path:
            continue
        file_path = Path(path)
        links.append({"name": file_path.name, "url": _media_url(file_path)})
    return links


def _media_url(path: Path) -> str:
    relative = path.resolve().relative_to(Path(settings.MEDIA_ROOT).resolve())
    return settings.MEDIA_URL + str(relative).replace("\\", "/")


def _records(frame: Any, limit: int) -> list[dict[str, Any]]:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return []
    return frame.head(limit).fillna("").to_dict(orient="records")


def _card_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "card_id": str(row.get("card_id", "")),
        "short_id": _short_id(row.get("card_id", "")),
        "region": row.get("region", "unknown"),
        "rules": int(row.get("suspicious_rule_count", 0) or 0),
        "max_day": _format_int(row.get("max_trips_per_day", 0)),
        "five_min": _format_int(row.get("max_trips_in_five_minutes", 0)),
        "hour": _format_int(row.get("max_trips_per_hour", 0)),
        "minute": _format_int(row.get("max_trips_per_minute", 0)),
        "flags": str(row.get("flag_titles", "")).split("; "),
    }


def _route_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "route": row.get("ROUTE_NUM", ""),
        "suspicious_tx": _format_int(row.get("suspicious_tx", 0)),
        "total_tx": _format_int(row.get("total_tx", 0)),
        "share": _format_percent(row.get("suspicious_share", 0)),
        "carrier": row.get("main_carrier", ""),
        "reasons": row.get("reasons", ""),
    }


def _terminal_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "terminal": row.get("TRM_ID", ""),
        "risk_score": _format_number(row.get("risk_score", 0), digits=1),
        "suspicious_tx": _format_int(row.get("suspicious_tx", 0)),
        "peak": _format_int(row.get("peak_tx_per_minute", 0)),
        "reasons": row.get("reasons", ""),
    }


def _rule_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": row.get("title", ""),
        "threshold": row.get("threshold", ""),
        "description": row.get("description", ""),
        "cards_hit": _format_int(row.get("cards_hit", 0)),
        "share": _format_percent(row.get("share_of_cards", 0)),
    }


def _region_label(region: Any) -> str:
    text = str(region or "").strip()
    if not text:
        return "Регион не указан"
    if text == "ALL_REGIONS":
        return "Все регионы"
    return f"Регион {text}"


def _human_metric_name(metric: Any) -> str:
    names = {
        "school_night_trips": "ночные поездки школьных карт",
        "max_trips_per_day": "поездки за день",
        "max_trips_in_five_minutes": "поездки за 5 минут",
        "max_trips_per_minute": "поездки за минуту",
        "max_trips_per_hour": "поездки за час",
        "max_routes_in_ten_minutes": "маршруты за 10 минут",
        "free_perk_count": "разные бесплатные льготы на карте",
    }
    return names.get(str(metric), "показатель активности")


def _threshold_value(row: dict[str, Any]) -> int:
    try:
        return int(float(row.get("value", 0)))
    except (TypeError, ValueError):
        return 0


def _human_threshold(row: dict[str, Any]) -> str:
    metric = str(row.get("metric", ""))
    operator = str(row.get("operator", "")).strip() or ">"
    value = _threshold_value(row)

    if metric == "school_night_trips":
        return "Карта попадет в риск, если у школьной льготы есть ночные поездки с 00:00 до 05:59."
    if metric == "max_trips_per_day":
        return f"Карта попадет в риск, если за один день у нее больше {value} поездок."
    if metric == "max_trips_in_five_minutes":
        return f"Карта попадет в риск, если за 5 минут будет {value} или больше поездок."
    if metric == "max_trips_per_minute":
        return f"Карта попадет в риск, если за одну минуту у нее больше {value} поездок."
    if metric == "max_trips_per_hour":
        return f"Карта попадет в риск, если за один час у нее больше {value} поездок."
    if metric == "max_routes_in_ten_minutes":
        return f"Карта попадет в риск, если за 10 минут появится {value} или больше разных маршрутов."
    if metric == "free_perk_count":
        return f"Карта попадет в риск, если на ней {value} или больше разных бесплатных льгот."
    return f"Карта попадет в риск, если показатель '{_human_metric_name(metric)}' {operator} {value}."


def _parse_baseline(baseline: Any) -> dict[str, float]:
    text = str(baseline or "")
    parsed: dict[str, float] = {}
    for key, value in re.findall(r"(median|q75|q98|max)=(-?\d+(?:\.\d+)?)", text):
        parsed[key] = float(value)
    return parsed


def _compact_number(value: float) -> str:
    if abs(value - round(value)) < 0.01:
        return _format_int(value)
    return _format_number(value, digits=1)


def _human_baseline(baseline: Any, metric: Any) -> str:
    stats = _parse_baseline(baseline)
    if not stats:
        return "Данных по региону мало, поэтому движок использовал безопасный минимальный порог."

    metric_name = _human_metric_name(metric)
    median = _compact_number(stats.get("median", 0))
    q98 = _compact_number(stats.get("q98", 0))
    maximum = _compact_number(stats.get("max", 0))
    return (
        f"Обычная картина региона: половина карт показывает не больше {median} ({metric_name}); "
        f"почти все укладываются до {q98}; самый большой выброс в файлах - {maximum}."
    )


def _baseline_stats(baseline: Any) -> list[dict[str, str]]:
    stats = _parse_baseline(baseline)
    if not stats:
        return []
    labels = {
        "median": "Медиана",
        "q75": "75% карт до",
        "q98": "98% карт до",
        "max": "Максимум",
    }
    return [
        {"label": labels[key], "value": _compact_number(stats[key])}
        for key in ("median", "q75", "q98", "max")
        if key in stats
    ]


def _human_method() -> str:
    return (
        "Порог не задан вручную: движок сравнил карты внутри региона и поставил границу там, "
        "где нормальное поведение заканчивается и начинается редкая нетипичная активность."
    )


def _analyst_method(metric: Any) -> str:
    if str(metric) == "school_night_trips":
        return (
            "Для школьных ночных поездок нормой считается отсутствие поездок ночью. Если в регионе такие случаи "
            "редки, даже небольшое значение становится поводом для ручной проверки."
        )
    return (
        "Движок берет распределение этой метрики по картам региона и сравнивает две границы: "
        "98-й процентиль и устойчивую границу Q75 + 3*IQR. Итоговый порог ставится по более осторожной "
        "границе и не опускается ниже защитного минимума."
    )


def _learned_rule_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "region": row.get("region", ""),
        "region_label": _region_label(row.get("region", "")),
        "title": row.get("title", ""),
        "metric": row.get("metric", ""),
        "operator": row.get("operator", ""),
        "value": _format_number(row.get("value", 0), digits=2),
        "baseline": row.get("baseline", ""),
        "method": row.get("method", ""),
        "human_threshold": _human_threshold(row),
        "human_baseline": _human_baseline(row.get("baseline", ""), row.get("metric", "")),
        "human_method": _human_method(),
        "explanation": row.get("explanation", ""),
        "metric_label": _human_metric_name(row.get("metric", "")),
        "cards_used": _format_int(row.get("cards_used", 0)),
        "baseline_stats": _baseline_stats(row.get("baseline", "")),
        "technical_threshold": f"{row.get('operator', '')} {_format_number(row.get('value', 0), digits=2)}".strip(),
        "analyst_method": _analyst_method(row.get("metric", "")),
    }


def _default_rules() -> list[dict[str, str]]:
    return [
        {
            "title": "Ночная активность школьной карты",
            "threshold": "адаптивно по региону",
            "description": "Проверяет ночные поездки льготных школьных карт.",
        },
        {
            "title": "Всплеск активности за 5 минут",
            "threshold": "рассчитывается по региону",
            "description": "Ищет плотные серии валидаций в коротком окне.",
        },
        {
            "title": "Аномально много поездок в минуту",
            "threshold": "рассчитывается по региону",
            "description": "Сравнивает минутную частоту с региональным хвостом.",
        },
        {
            "title": "Слишком много поездок за день",
            "threshold": "рассчитывается по региону",
            "description": "Выделяет карты с дневной активностью выше региональной нормы.",
        },
        {
            "title": "Много маршрутов за 10 минут",
            "threshold": "рассчитывается по региону",
            "description": "Ловит быстрое переключение маршрутов.",
        },
    ]


def _format_int(value: Any) -> str:
    try:
        return f"{int(float(value)):,}".replace(",", " ")
    except (TypeError, ValueError):
        return "0"


def _format_percent(value: Any) -> str:
    try:
        return f"{float(value) * 100:.1f}%"
    except (TypeError, ValueError):
        return "0.0%"


def _format_number(value: Any, digits: int = 2) -> str:
    try:
        return f"{float(value):.{digits}f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return "0"


def _number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _short_id(value: Any) -> str:
    text = str(value)
    if len(text) <= 10:
        return text
    return text[-10:]

"""Districts' quarterly sale figures from the Real Estate General Authority's indicators
platform (rei.rega.gov.sa): deals and the average price of a square metre, for one kind of
unit at a time.

The platform's terms forbid copying its content without the Authority's written approval. The
owner asked for it and reported the Authority's written approval on 2026-11-27: the figures
are for the platform's own staff, with the Authority named beside every one of them.

A city's public page carries its charts' figures inside the page, and takes the charts'
filters the way its own controls set them: one `encodedParams` value, the base64 of a JSON
object. Any other query is turned away by the site's firewall. The site has no robots.txt.
"""
import base64
import json
import re
from urllib.parse import quote, urlencode

SITE = "https://rei.rega.gov.sa"
# Says who is asking; the platform is never presented as a browser.
USER_AGENT = "RehletElezzSync/1.0"

LAND, VILLA, FLAT, FLOOR, DUPLEX = "قطعة أرض-سكني", "فيلا", "شقة", "دور", "دوبلكس"
# The kinds of unit the average price per metre is published for.
UNIT_TYPES = (LAND, VILLA, FLAT, FLOOR, DUPLEX)
# The chart whose districts carry every figure: the average price per metre.
CHART = "avgMeterPrice"

_PUSHED = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
_DISTRICT_OPTIONS = re.compile(r'"districtFilter":\{"options":(\[)')
_CHART_DATA = re.compile(r'"data":(\[\{)')
_RENT_INDEX = re.compile(r'"rentalIndicators":(\[\{"label")')
_LINE_CHARTS = re.compile(r'"lineCharts":(\[\{"label")')
_PERIOD = re.compile(r"^(\d{4})[ _-]?(Q?)(\d{1,2})$")
# The whole city on a chart: every kind of unit together.
EVERY_KIND = "الكل"
# The city-wide lines the pages carry besides the sale charts, by a word of their title.
LINE_KEYS = (("الايجار الى الدخل", "rent_to_income"), ("تغير أسعار الإيجارات", "rental_increase"))
# The firewall's page is a few lines long; a city's page is hundreds of thousands.
_SHORT_PAGE = 2000


def city_url(city, districts=(), unit_type=None):
    """The city's public page, with its price chart set to these districts and this unit type."""
    url = f"{SITE}/ar/cities/{quote(city)}"
    if not districts:
        return url
    filters = {f"{CHART}District": ",".join(districts), f"{CHART}PropertyType": unit_type}
    packed = json.dumps(filters, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return f"{url}?{urlencode({'encodedParams': base64.b64encode(packed).decode('ascii')})}"


def was_rejected(html):
    """Whether the site's firewall answered instead of the page."""
    return len(html) < _SHORT_PAGE and "Request Rejected" in html


def embedded_data(html):
    """The data the page carries for its own charts, as one text."""
    parts = []
    for pushed in _PUSHED.finditer(html):
        try:
            parts.append(json.loads(pushed.group(1)))
        except ValueError:
            continue
    return "".join(parts)


def district_names(data):
    """The districts the city's charts can be asked about, in the page's order."""
    found = _DISTRICT_OPTIONS.search(data)
    if not found:
        return []
    try:
        options, _ = json.JSONDecoder().raw_decode(data, found.start(1))
    except ValueError:
        return []
    names = [option.get("value") for option in options if isinstance(option, dict)]
    return list(dict.fromkeys(name for name in names if name))


def quarter_rows(data):
    """[{"district", "unit_type", "year", "quarter", "deals", "average", "total_price",
    "total_area"}] for every district and quarter the page's price chart holds. The city's own
    line on the chart is left out, and so is a quarter with no deals."""
    rows, decoder = {}, json.JSONDecoder()
    for chart in _CHART_DATA.finditer(data):
        try:
            found, _ = decoder.raw_decode(data, chart.start(1))
        except ValueError:
            continue
        for row in found:
            # Only a district's row on the price chart names its city beside the average.
            if not isinstance(row, dict) or "city_name" not in row or "AvgMeterPrice" not in row:
                continue
            try:
                parsed = {
                    "district": str(row["district_name"]).strip(),
                    "unit_type": str(row["type_category"]).strip(),
                    "year": int(row["YearNumber"]),
                    "quarter": int(row["QuarterNumber"]),
                    "deals": int(row["DeedCount"]),
                    "average": float(row["AvgMeterPrice"]),
                    "total_price": float(row.get("TotalRealEstatePrice") or 0),
                    "total_area": float(row.get("TotalArea") or 0),
                }
            except (KeyError, TypeError, ValueError):
                continue
            if parsed["district"] and parsed["deals"] > 0 and parsed["average"] > 0 and 1 <= parsed["quarter"] <= 4:
                rows[(parsed["district"], parsed["unit_type"], parsed["year"], parsed["quarter"])] = parsed
    return list(rows.values())


def _period(text):
    """"2026 Q3" / "2026_Q3" -> "2026-Q3", "2026_9" -> "2026-09"; None for anything else."""
    found = _PERIOD.match(str(text or "").strip())
    if not found:
        return None
    year, quarterly, number = found.group(1), found.group(2), int(found.group(3))
    if quarterly:
        return f"{year}-Q{number}" if 1 <= number <= 4 else None
    return f"{year}-{number:02d}" if 1 <= number <= 12 else None


def _points(key, label, series):
    points = []
    for point in series if isinstance(series, list) else []:
        if not isinstance(point, dict):
            continue
        period = _period(point.get("time_index"))
        try:
            value = float(point["value"])
            change = float(point["change"]) if point.get("change") is not None else None
        except (KeyError, TypeError, ValueError):
            continue
        if period:
            points.append({"key": key, "label": label, "period": period, "value": value, "change": change, "count": None})
    return points


def city_indicators(data, city):
    """[{"key", "label", "period", "value", "change", "count"}]: what the page carries about
    the city as a whole, with no more asked of the site than the page itself.

    `key` is "sale_metre:<unit type>" for the city's line on the price chart (`value` SAR a
    square metre, `count` the deals; the unit type is "الكل" on the plain page),
    "rental_index:<label>" for the city's rental price indices, "rent_to_income" and
    "rental_increase". `period` is "2026-Q3" or "2026-09"; `change` is in percent from the
    period before, where the page gives it."""
    found, decoder = {}, json.JSONDecoder()

    def keep(points):
        for point in points:
            found[(point["key"], point["period"])] = point

    for chart in _CHART_DATA.finditer(data):
        try:
            rows, _ = decoder.raw_decode(data, chart.start(1))
        except ValueError:
            continue
        for row in rows:
            # The city's own line: named for the city, with no city beside its name.
            if not isinstance(row, dict) or "city_name" in row or row.get("district_name") != city:
                continue
            try:
                unit_type = str(row["type_category"]).strip()
                point = {
                    "key": f"sale_metre:{unit_type}", "label": unit_type,
                    "period": f"{int(row['YearNumber'])}-Q{int(row['QuarterNumber'])}",
                    "value": float(row["AvgMeterPrice"]), "count": int(row["DeedCount"]),
                    "change": float(row["ChangeInMeterPrice"]) if row.get("ChangeInMeterPrice") is not None else None,
                }
            except (KeyError, TypeError, ValueError):
                continue
            # The same line sits on every chart; the price chart's own copy comes last and wins.
            if unit_type and point["value"] > 0:
                keep([point])
    for pattern, named in ((_RENT_INDEX, None), (_LINE_CHARTS, LINE_KEYS)):
        for chart in pattern.finditer(data):
            try:
                lines, _ = decoder.raw_decode(data, chart.start(1))
            except ValueError:
                continue
            for line in lines:
                if not isinstance(line, dict) or not isinstance(line.get("label"), str):
                    continue
                label = line["label"].strip()
                if named is None:
                    key = f"rental_index:{label}"
                else:
                    key = next((name for word, name in named if word in label), None)
                if key:
                    keep(_points(key, label, line.get("data")))
    return list(found.values())

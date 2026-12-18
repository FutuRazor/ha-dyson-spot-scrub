"""Validated rectangular zone cleaning (robot coordinates in metres)."""
import math


def rectangle_points(rectangle):
    """Convert [xmin, ymin, xmax, ymax] to the app's ordered corner objects."""
    if not isinstance(rectangle, (list, tuple)) or len(rectangle) != 4:
        raise ValueError("Rectangle must contain exactly four coordinates")
    if any(isinstance(v, bool) or not isinstance(v, (int, float))
           or not math.isfinite(v) for v in rectangle):
        raise ValueError("Coordinates must be finite numbers in metres")
    xmin, ymin, xmax, ymax = rectangle
    if xmin >= xmax or ymin >= ymax:
        raise ValueError("Rectangle must have positive width and height")
    return [{"x": x, "y": y} for x, y in
            ((xmin, ymin), (xmin, ymax), (xmax, ymax), (xmax, ymin))]


def spot_zone_entries(rectangles):
    """Build the whole START list before any dock action or MQTT publish."""
    if not isinstance(rectangles, (list, tuple)) or not rectangles:
        raise ValueError("Expected a non-empty list of rectangles")
    zones = []
    for index, rectangle in enumerate(rectangles, start=1):
        try:
            points = rectangle_points(rectangle)
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"Rectangle {index}: {exc}") from exc
        zones.append({"id": str(index), "points": points})
    return zones


def validate_map_id(value):
    """Require an explicit map; never silently target a different floor."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError("Map ID must be a positive integer or numeric string")
    value = str(value)
    if not value.isascii() or not value.isdecimal() or int(value) <= 0:
        raise ValueError("Map ID must be a positive integer or numeric string")
    return str(int(value))


def validate_zone_strategy(value):
    """Accept only power strings verified in app zone-start captures."""
    if not isinstance(value, str) or value not in ("auto", "boost", "quiet", "quick"):
        raise ValueError("Unsupported zone cleaning strategy")
    return value


def validate_zone_mode(value):
    """Accept the four cleanType strings captured from app zone starts."""
    if not isinstance(value, str) or value not in ("vacuum", "vacuumAndMop", "mop", "vacuumThenMop"):
        raise ValueError("Unsupported zone cleaning mode")
    return value


def validate_zone_water(value):
    """Accept the four captured waterLevel strings."""
    if not isinstance(value, str) or value not in ("veryLow", "low", "medium", "high"):
        raise ValueError("Unsupported zone water level")
    return value


def validate_zone_passes(value):
    """Keep independent dry/mop counts bounded, including experimental repeats."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value not in (1, 2):
        raise ValueError("Zone passes must be 1 or 2")
    return int(value)


_ZONE_OPTIONS = {
    "cleaning_strategy": ("cleaningStrategy", validate_zone_strategy),
    "clean_type": ("cleanType", validate_zone_mode),
    "water_level": ("waterLevel", validate_zone_water),
    "mop_passes": ("mopPasses", validate_zone_passes),
    "dry_passes": ("dryPasses", validate_zone_passes),
}


def zone_setting_overrides(zone_settings, count):
    """Validate partial HA settings and map them to Dyson fields by rectangle ID."""
    if not isinstance(zone_settings, dict):
        raise ValueError("zone_settings must be an object keyed by rectangle number")
    if not zone_settings:
        return {}
    valid_ids = {str(i) for i in range(1, count + 1)}
    overrides = {}
    for key, options in zone_settings.items():
        # YAML can supply an unquoted integer or a quoted string for the same ID.
        zone_id = str(key)
        if not isinstance(key, (str, int)) or zone_id not in valid_ids:
            raise ValueError(f"zone_settings keys must be rectangle numbers from 1 to {count}")
        if zone_id in overrides:
            raise ValueError(f"Duplicate settings for rectangle {zone_id}")
        if not isinstance(options, dict):
            raise ValueError(f"Rectangle {zone_id}: expected a settings object")
        overrides[zone_id] = {}
        for field, value in options.items():
            if field not in _ZONE_OPTIONS:
                raise ValueError(f"Rectangle {zone_id}: unknown setting {field}")
            wire_key, validate = _ZONE_OPTIONS[field]
            try:
                overrides[zone_id][wire_key] = validate(value)
            except ValueError as exc:
                raise ValueError(f"Rectangle {zone_id}, {field}: {exc}") from exc
    return overrides

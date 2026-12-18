# Zone cleaning

`dyson_spot_scrub.clean_zone` cleans one rectangle on the active map, like the
MyDyson app's **Target** mode. The floor-map camera publishes a calibration so a
card can turn a rectangle drawn on the map into robot coordinates, with no user
calibration. The [Dyson Cleaning Planner Card](https://github.com/FutuRazor/dyson-cleaning-planner-card)
uses both. Built and hardware-tested by FutuRazor (#39, #44).

All four cleaning modes, four power levels and four water levels follow
Spot+Scrub AI app captures from 8–11 November 2026 and live runs. The action is
offered on the **Spot+Scrub AI only** until an owner of another model confirms
the same payload. Room actions and saved room settings are unchanged.

## Action contract

All three fields are required:

| Field | Format | Meaning |
| --- | --- | --- |
| `entity_id` | One vacuum entity ID | Exactly one robot belonging to this integration |
| `map_id` | Positive numeric string | Must match the robot's current `persistentMapId` |
| `rectangle` | `[x_min, y_min, x_max, y_max]` | Finite numeric robot coordinates in metres; width and height must be positive |

Optional settings (omitting them preserves the original vacuum-only defaults):

| Field | Accepted values | Default |
| --- | --- | --- |
| `clean_type` | `vacuum`, `vacuumAndMop`, `mop`, `vacuumThenMop` | `vacuum` |
| `cleaning_strategy` | `auto`, `boost`, `quiet`, `quick` | `auto` |
| `water_level` | `veryLow`, `low`, `medium`, `high` | `low` |
| `mop_passes` | Integer 1 or 2 | 1 |
| `dry_passes` | Integer 1 or 2 | 1 |

**Passes:** in hardware tests, `mop_passes: 2` repeats the clean for every
cleaning mode: two passes in vacuum-only mode, and one vacuum pass followed by
two mop passes with `vacuumThenMop`. `dry_passes: 2` had no effect, so leave it
at 1. This matches the Spot+Scrub AI's room settings, where one passes setting
covers every cleaning mode.


The vacuum exposes its current map as the `map_id` attribute. A map change
rejects an old selection; this action does not switch maps or relocate the robot.
Normal start-readiness checks apply, including offline, returning, washing and
emptying, and a zone is refused while a room sequence is running. Drying is cancelled before starting, using the existing command.
Concurrent start preparation is rejected using the existing start lock.

The integration sends **one** legacy `START` with
`cleaningMode: spotZoneConfigured`. Its `cleaningProgramme` contains the map ID,
one `spotZones` entry, and `defaultSpotZoneSettings` containing the chosen values.
`isUvScanOn: true` remains the captured constant; no UV control is inferred.
The cloud generated `service.set_areas_start` in the capture, so the integration
does not send a second JDM start or write room preferences.

Action completion means the local MQTT client accepted the command. It does not
prove the robot accepted the zone or started. There is no automatic retry and no
optimistic change to the vacuum state.

## Experimental multi-zone test (RB05)

`dyson_spot_scrub.clean_zones` sends **one** `spotZoneConfigured` START for
two or more rectangles on the same active map. Use the existing `clean_zone`
action for one rectangle. In vacuum-only tests on one RB05, the robot cleaned
two rectangles in order and started cleaning the third rectangle in another
run before a manual return to the dock. The maximum number of rectangles is
unknown. There is no queue, automatic retry or fallback to individual jobs.

In the planner, copy the `rectangle` arrays from two separate YAML previews
on the same map. Choose small, reachable, non-overlapping areas with a gap.
In Home Assistant, open **Developer tools → Actions** and switch to YAML.
Replace the example entity, map ID and **both** example rectangles before running.

```yaml
action: dyson_spot_scrub.clean_zones
data:
  entity_id: vacuum.my_robot
  map_id: "123"
  rectangles:
    - [2.5, -1.0, 4.0, -0.5]
    - [-2.0, 0.0, -1.0, 1.0]
  clean_type: vacuum
  cleaning_strategy: auto
  water_level: low
  mop_passes: 1
  dry_passes: 1
```

All rectangles use the single-zone coordinate format and share one set of
options by default. An invalid rectangle rejects the entire request before any dock action.
The integration assigns string IDs `"1"`, `"2"`, … in input order. Normal model,
map, readiness and sequence checks still apply.

1. Enable integration debug logging and run the action once from a ready robot.
2. Look for `Sending experimental spotZoneConfigured START with 2 rectangles`.
   If a cloud-generated `service.set_areas_start` is visible, check whether it
   contains both areas. Do not send a second command.
3. Check actual cleaning passes in both areas and whether the robot returns to
   the dock between them. Crossing an area in transit does not count. A successful
   service call only confirms local submission.
4. If both areas were cleaned, wait for readiness and reverse their order in a
   separate test. Redact personal details before sharing logs.

### Experimental settings per rectangle

Only `clean_zones` accepts `zone_settings`. Keys refer to positions in
`rectangles`, starting at 1. Renumber them if you change the list order.
Use any subset of `cleaning_strategy`, `clean_type`, `water_level`, `mop_passes`
and `dry_passes` with the same values as the shared options above.
An unknown field, invalid value, duplicate rectangle number or number outside
the list stops the entire request before any dock action or MQTT message.

With `zone_settings` omitted or empty, the START message is unchanged.
With entries present, the integration keeps `defaultSpotZoneSettings` and adds
a complete `settings` object to each entry of `spotZones`. Each rectangle
inherits its unspecified values from the shared settings. Dyson may ignore
the nested objects or reject the request. Choose shared settings that are
suitable for **every** rectangle, even if Dyson ignores all overrides.

For a vacuum-only test, replace the example entity, map and all three
rectangles with known values. Use the same three rectangles without
`zone_settings` for a comparison.

```yaml
action: dyson_spot_scrub.clean_zones
data:
  entity_id: vacuum.my_robot
  map_id: "123"
  rectangles:
    - [0, 0, 1, 1]
    - [2, 0, 3, 1]
    - [4, 0, 5, 1]
  clean_type: vacuum
  cleaning_strategy: auto
  zone_settings:
    "1":
      cleaning_strategy: quiet
    "2":
      cleaning_strategy: boost
    "3":
      cleaning_strategy: quiet
```

In the debug log, compare `Experimental spotZones[].settings` and the
outgoing START with the cloud-generated `service.set_areas_start`.
Check for a change in the power settings sent to the robot and listen for
quiet, boost, then quiet during actual cleaning passes. The outgoing message
alone only verifies what Home Assistant asked for.

## Camera calibration for the card

The floor-map camera exposes `map_calibration` after successfully rendering a
georeferenced PNG whose map ID matches the robot's active map. No calibration is
exposed for an error image, a map without an ID, or a mismatched map.

| Attribute | Meaning |
| --- | --- |
| `version` | `1` |
| `map_id` | Map ID belonging to the rendered image |
| `units` | `m` |
| `image_width`, `image_height` | Original PNG dimensions in pixels |
| `pixels_per_metre` | Actual render scale, including the large-image size cap |
| `padding` | Pixel margin inside the PNG |
| `min_x`, `max_y` | Bounds used by that render, including the map margin |
| `image_sha256` | SHA-256 of the exact original PNG bytes |

For an unrotated original image pixel `(px, py)`:

```text
x = min_x + (px - padding) / pixels_per_metre
y = max_y - (py - padding) / pixels_per_metre
```

Before converting pointer coordinates, the card must undo its own rotation,
scaling, cropping and letterboxing. Coordinates refer to the image, not the
camera element's surrounding container. Convert the rectangle corners and take
the minimum/maximum coordinates for the action. Do not use the whole-apartment
test rectangle as the image extent: padding and live-path bounds can differ.

Camera state and image requests are separate. The card must match the downloaded
original PNG's SHA-256 to the calibration before allowing selection/start, and
freeze that image/calibration pair while editing. Fetch again if they do not
match. Do not use a resized or transcoded proxy image for this comparison.
Calibration follows retained images and rendering failures; a map change or
image reset clears it. This is geometry, not obstacle detection: it does not
certify a selected region is reachable or belongs to a room.

## Testing on hardware

1. Install the integration and restart Home Assistant. Open the floor-map camera so
   it renders a frame. Check `map_calibration` on the camera and `map_id` on the
   vacuum in Developer tools → States.
2. Select a small known area from that calibrated image. The card performs the
   conversion.
3. In Developer tools → Actions, run `dyson_spot_scrub.clean_zone`, targeting
   your vacuum and supplying that map ID and rectangle. Do not copy arbitrary
   example coordinates from another home.
4. Confirm one start announcement, the requested mode and passes in the selected area,
   and unchanged room settings. Capture debug messages around the action and
   subsequent robot telemetry for comparison with the app.
5. Check that the existing room clean, return-to-dock and drying controls still
   work. The normal readiness guards must also reject a new zone while busy.

Offline regression command: `python -m unittest discover -s tests -v`.
Test data uses invented identifiers; no raw personal capture is included.

## Capture evidence

The 11 November capture contains eight Vacuum and Mop START requests, each
followed by its cloud-generated JDM command. `cleanType: vacuumAndMop` maps to
mode 1; power auto/quick/quiet/boost maps to wind 0/3/2/1; water
veryLow/low/medium/high maps to 99/0/1/2. Mop passes 1/2 map to clean_count 0/1.
A second capture confirms mop (mode 2, two passes) and vacuumThenMop (mode 3,
one pass). Errors deliberately prevented execution: these captures verify the
command encoding, not completed cleaning runs. No personal identifiers or raw
capture files are included here.

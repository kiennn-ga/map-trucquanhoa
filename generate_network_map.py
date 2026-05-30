from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

import folium


DEFAULT_CENTER = (48.137, 11.575)
DEFAULT_ZOOM = 12


LINE_COLORS = {
    "U1": "#2e7d32",
    "U2": "#d32f2f",
    "U3": "#f57c00",
    "U4": "#1976d2",
    "U5": "#5d4037",
    "U6": "#6a1b9a",
    "S1": "#90caf9",
    "S2": "#1565c0",
    "S3": "#00897b",
    "S4": "#7b1fa2",
    "S5": "#c2185b",
    "S6": "#558b2f",
    "S7": "#ffb300",
    "S8": "#283593",
}

FALLBACK_PALETTE = [
    "#1b5e20",
    "#b71c1c",
    "#e65100",
    "#0d47a1",
    "#4a148c",
    "#00695c",
    "#827717",
    "#37474f",
]


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as file_obj:
        return json.load(file_obj)


def normalize_station_payload(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("stations", "data", "features"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    raise ValueError("Unsupported stations JSON structure.")


def normalize_edges_payload(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        # If the payload is a list of station objects (each with 'neighbors'),
        # build an edges list derived from those neighbor entries.
        if any(isinstance(item, dict) and item.get("neighbors") for item in payload):
            edges: List[Dict[str, Any]] = []
            for station in payload:
                from_id = str(station.get("id", "")).strip()
                from_name = station.get("name")
                neighbors = station.get("neighbors") or []
                for n in neighbors:
                    to_id = n.get("to") or n.get("to_id") or ""
                    if not to_id:
                        continue
                    edge = {
                        "from_id": from_id,
                        "from_name": from_name,
                        "to_id": to_id,
                        "to_name": n.get("to_name") or None,
                        "distance_km": n.get("distance_km") or n.get("distance") or None,
                        "time_min": n.get("time_min") or n.get("time") or None,
                        "price_estimate_eur": n.get("price_estimate_eur") or n.get("price_estimate") or None,
                        "line": n.get("line") or n.get("type") or "",
                    }
                    edges.append(edge)
            return edges
        return payload
    if isinstance(payload, dict):
        for key in ("connections", "edges", "data", "features"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    raise ValueError("Unsupported edges JSON structure.")


def build_station_index(stations: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    station_index: Dict[str, Dict[str, Any]] = {}
    for station in stations:
        station_id = str(station.get("id", "")).strip()
        if not station_id:
            continue
        station_index[station_id] = station
    return station_index


def station_lines_text(station: Dict[str, Any]) -> str:
    lines = station.get("children") or []
    if not isinstance(lines, list):
        return ""
    return ", ".join(str(line) for line in lines)


def is_transfer_edge(edge: Dict[str, Any]) -> bool:
    line_value = str(edge.get("line", "")).strip().upper()
    type_value = str(edge.get("type", "")).strip().lower()
    return line_value == "TRANSFER" or type_value == "transfer"


def line_color(line_name: str) -> str:
    normalized = str(line_name).strip().upper()
    if normalized in LINE_COLORS:
        return LINE_COLORS[normalized]

    digest = hashlib.md5(normalized.encode("utf-8")).hexdigest()
    index = int(digest[:8], 16) % len(FALLBACK_PALETTE)
    return FALLBACK_PALETTE[index]


def get_edge_endpoints(
    edge: Dict[str, Any], station_index: Dict[str, Dict[str, Any]]
) -> Tuple[Dict[str, Any] | None, Dict[str, Any] | None]:
    from_station = station_index.get(str(edge.get("from_id", "")))
    to_station = station_index.get(str(edge.get("to_id", "")))
    return from_station, to_station


def offset_transfer_coordinates(
    lat: float,
    lon: float,
    edge_key: str,
    meters: float = 25.0,
) -> Tuple[Tuple[float, float], Tuple[float, float]]:
    digest = hashlib.md5(edge_key.encode("utf-8")).hexdigest()
    angle_seed = int(digest[:8], 16) / 0xFFFFFFFF
    angle = angle_seed * math.tau

    lat_shift = (meters * math.sin(angle)) / 111_320.0
    lon_shift = (meters * math.cos(angle)) / (111_320.0 * max(math.cos(math.radians(lat)), 0.25))

    return (lat - lat_shift, lon - lon_shift), (lat + lat_shift, lon + lon_shift)


def edge_coordinates(
    edge: Dict[str, Any],
    from_station: Dict[str, Any],
    to_station: Dict[str, Any],
) -> List[Tuple[float, float]]:
    from_lat = float(from_station["lat"])
    from_lon = float(from_station["lon"])
    to_lat = float(to_station["lat"])
    to_lon = float(to_station["lon"])

    if is_transfer_edge(edge) and abs(from_lat - to_lat) < 1e-9 and abs(from_lon - to_lon) < 1e-9:
        edge_key = f'{edge.get("from_id", "")}-{edge.get("to_id", "")}-{edge.get("line", "TRANSFER")}'
        start, end = offset_transfer_coordinates(from_lat, from_lon, edge_key)
        return [start, end]

    return [(from_lat, from_lon), (to_lat, to_lon)]


def build_station_popup(station: Dict[str, Any]) -> str:
    name = html.escape(str(station.get("name", "Unknown station")))
    station_id = html.escape(str(station.get("id", "")))
    lines = html.escape(station_lines_text(station) or "N/A")
    lat = station.get("lat", "")
    lon = station.get("lon", "")

    return f"""
    <div style="font-family: Arial, sans-serif; min-width: 220px;">
      <div style="font-size: 15px; font-weight: 700; margin-bottom: 6px;">{name}</div>
      <div><strong>ID:</strong> {station_id}</div>
      <div><strong>Lines:</strong> {lines}</div>
      <div><strong>Lat/Lon:</strong> {lat}, {lon}</div>
    </div>
    """


def build_station_tooltip(station: Dict[str, Any]) -> str:
    name = html.escape(str(station.get("name", "Unknown station")))
    station_id = html.escape(str(station.get("id", "")))
    lines = html.escape(station_lines_text(station) or "N/A")
    return f"{name} | {station_id} | {lines}"


def build_edge_tooltip(edge: Dict[str, Any], from_station: Dict[str, Any], to_station: Dict[str, Any]) -> str:
    from_name = html.escape(str(edge.get("from_name") or from_station.get("name") or edge.get("from_id", "")))
    to_name = html.escape(str(edge.get("to_name") or to_station.get("name") or edge.get("to_id", "")))
    line_name = html.escape(str(edge.get("line", "")))
    time_min = html.escape(str(edge.get("time_min", "")))
    distance_km = html.escape(str(edge.get("distance_km", "")))
    return (
        f"{from_name} → {to_name}<br>"
        f"Line: {line_name}<br>"
        f"Time: {time_min} min<br>"
        f"Distance: {distance_km} km"
    )


def add_legend(map_obj: folium.Map) -> None:
    legend_html = """
    <div style="
        position: fixed;
        bottom: 28px;
        left: 28px;
        z-index: 9999;
        background: rgba(255, 255, 255, 0.95);
        border: 1px solid rgba(0,0,0,0.12);
        border-radius: 10px;
        padding: 12px 14px;
        box-shadow: 0 8px 24px rgba(0,0,0,0.12);
        font-family: Arial, sans-serif;
        font-size: 13px;
        min-width: 220px;
    ">
      <div style="font-weight: 700; margin-bottom: 8px;">Legend</div>
      <div style="display:flex; align-items:center; gap:8px; margin-bottom: 6px;">
        <span style="width:14px; height:14px; border-radius:50%; display:inline-block; background:#1976d2; border:2px solid white; box-shadow:0 0 0 1px rgba(0,0,0,0.15);"></span>
        <span>Stations</span>
      </div>
      <div style="display:flex; align-items:center; gap:8px; margin-bottom: 6px;">
        <span style="width:22px; height:0; border-top:3px solid #2e7d32; display:inline-block;"></span>
        <span>Regular line</span>
      </div>
      <div style="display:flex; align-items:center; gap:8px;">
        <span style="width:22px; height:0; border-top:3px dashed #777; display:inline-block;"></span>
        <span>Transfer walk</span>
      </div>
    </div>
    """
    map_obj.get_root().html.add_child(folium.Element(legend_html))


def create_map(stations_path: Path, edges_path: Path, output_path: Path) -> None:
    stations_payload = normalize_station_payload(load_json(stations_path))
    edges_payload = normalize_edges_payload(load_json(edges_path))

    station_index = build_station_index(stations_payload)

    transit_map = folium.Map(
        location=list(DEFAULT_CENTER),
        zoom_start=DEFAULT_ZOOM,
        tiles="CartoDB positron",
        control_scale=True,
    )

    stations_layer = folium.FeatureGroup(name="Stations", show=True)
    edges_layer = folium.FeatureGroup(name="Connections", show=True)

    for station in stations_payload:
        try:
            lat = float(station["lat"])
            lon = float(station["lon"])
        except (KeyError, TypeError, ValueError):
            continue

        tooltip_text = build_station_tooltip(station)
        popup_html = build_station_popup(station)

        folium.CircleMarker(
            location=(lat, lon),
            radius=5,
            color="#0f172a",
            weight=2,
            fill=True,
            fill_color="#3b82f6",
            fill_opacity=0.9,
            tooltip=folium.Tooltip(tooltip_text, sticky=True),
            popup=folium.Popup(popup_html, max_width=320),
        ).add_to(stations_layer)

    for edge in edges_payload:
        from_station, to_station = get_edge_endpoints(edge, station_index)
        if not from_station or not to_station:
            continue

        transfer = is_transfer_edge(edge)
        color = "#777777" if transfer else line_color(str(edge.get("line", "")))
        weight = 2 if transfer else 4
        dash_array = "5, 10" if transfer else None
        opacity = 0.75 if transfer else 0.9

        coords = edge_coordinates(edge, from_station, to_station)
        tooltip_text = build_edge_tooltip(edge, from_station, to_station)

        folium.PolyLine(
            locations=coords,
            color=color,
            weight=weight,
            opacity=opacity,
            dash_array=dash_array,
            tooltip=folium.Tooltip(tooltip_text, sticky=True),
        ).add_to(edges_layer)

    stations_layer.add_to(transit_map)
    edges_layer.add_to(transit_map)
    folium.LayerControl(collapsed=False).add_to(transit_map)
    add_legend(transit_map)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    transit_map.save(str(output_path))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build an interactive transit network map for Munich.")
    parser.add_argument("--stations", default="stations_with_transfers.json", help="Path to stations JSON file.")
    parser.add_argument("--edges", default="edges_with_transfers.json", help="Path to edges JSON file.")
    parser.add_argument("--output", default="index.html", help="Output HTML file.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    base_dir = Path(__file__).resolve().parent
    stations_path = (base_dir / args.stations).resolve()
    edges_path = (base_dir / args.edges).resolve()
    output_path = (base_dir / args.output).resolve()

    if not stations_path.exists():
        raise FileNotFoundError(f"Stations file not found: {stations_path}")
    if not edges_path.exists():
        raise FileNotFoundError(f"Edges file not found: {edges_path}")

    create_map(stations_path, edges_path, output_path)
    print(f"Generated map: {output_path}")


if __name__ == "__main__":
    main()
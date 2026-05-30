import json
import os

with open('stations_with_transfers.json', 'r', encoding='utf-8') as f:
    original_stations = json.load(f)

with open('edges_with_transfers.json', 'r', encoding='utf-8') as f:
    edges_data = json.load(f)
original_edges = edges_data['connections']

# Helper to generate new ID
def make_id(line, old_id):
    parts = old_id.split('_', 1)
    suffix = parts[1] if len(parts) > 1 else old_id
    return f"{line.upper()}_{suffix}"

new_stations_dict = {}
# Mapping from old physical ID to list of new IDs
physical_to_logical = {}

for s in original_stations:
    old_id = s['id']
    physical_to_logical[old_id] = []
    lines = s.get('children', [])
    
    if not lines:
        # Just in case there are no lines
        lines = [old_id.split('_')[0]]

    for line in lines:
        nid = make_id(line, old_id)
        if nid not in new_stations_dict:
            new_station = {
                "id": nid,
                "name": s['name'],
                "lat": s['lat'],
                "lon": s['lon'],
                "children": [line],
                "neighbors": []
            }
            new_stations_dict[nid] = new_station
            physical_to_logical[old_id].append(nid)

new_edges = []

# Generate Transfer edges within the same physical station
for old_id, logical_ids in physical_to_logical.items():
    name = next(s['name'] for s in original_stations if s['id'] == old_id)
    for id1 in logical_ids:
        for id2 in logical_ids:
            if id1 != id2:
                new_edges.append({
                    "from_id": id1,
                    "from_name": name,
                    "to_id": id2,
                    "to_name": name,
                    "distance_km": 0,
                    "time_min": 5,
                    "price_estimate_eur": 0,
                    "line": "Transfer"
                })

# Set of processed physical edges to avoid duplicating if the original JSON had multiple entries
processed_physical_edges = set()

for e in original_edges:
    from_old = e['from_id']
    to_old = e['to_id']
    
    if from_old not in physical_to_logical or to_old not in physical_to_logical:
        continue
        
    edge_key = (from_old, to_old)
    
    if e['line'] == 'Transfer' or e['line'] == 'Walk':
        # Walking between two DIFFERENT physical stations
        if edge_key not in processed_physical_edges:
            for l_from in physical_to_logical[from_old]:
                for l_to in physical_to_logical[to_old]:
                    new_edges.append({
                        "from_id": l_from,
                        "from_name": e['from_name'],
                        "to_id": l_to,
                        "to_name": e['to_name'],
                        "distance_km": e['distance_km'],
                        "time_min": e['time_min'],
                        "price_estimate_eur": e['price_estimate_eur'],
                        "line": "Transfer"
                    })
            processed_physical_edges.add(edge_key)
    else:
        # Route edge. Intersect lines.
        if edge_key not in processed_physical_edges:
            # Get original stations
            s_from = next((s for s in original_stations if s['id'] == from_old), None)
            s_to = next((s for s in original_stations if s['id'] == to_old), None)
            
            if s_from and s_to:
                lines_from = set(s_from.get('children', []))
                lines_to = set(s_to.get('children', []))
                shared_lines = lines_from.intersection(lines_to)
                
                # In rare cases, the original line might not be in the intersection if data was dirty.
                # We enforce the intersection.
                for line in shared_lines:
                    nid_from = make_id(line, from_old)
                    nid_to = make_id(line, to_old)
                    
                    new_edges.append({
                        "from_id": nid_from,
                        "from_name": e['from_name'],
                        "to_id": nid_to,
                        "to_name": e['to_name'],
                        "distance_km": e['distance_km'],
                        "time_min": e['time_min'],
                        "price_estimate_eur": e['price_estimate_eur'],
                        "line": line
                    })
            processed_physical_edges.add(edge_key)

# Deduplicate edges just in case
unique_edges = {}
for e in new_edges:
    key = (e['from_id'], e['to_id'], e['line'])
    if key not in unique_edges:
        unique_edges[key] = e

final_edges = list(unique_edges.values())

# Populate neighbors array for stations
for e in final_edges:
    from_id = e['from_id']
    if from_id in new_stations_dict:
        new_stations_dict[from_id]['neighbors'].append({
            "to": e['to_id'],
            "distance": e['distance_km'],
            "time": e['time_min'],
            "price_estimate": e['price_estimate_eur']
        })

final_stations = list(new_stations_dict.values())

edges_data['connections'] = final_edges
edges_data['total_connections'] = len(final_edges)

with open('stations_with_transfers.json', 'w', encoding='utf-8') as f:
    json.dump(final_stations, f, indent=2)

with open('edges_with_transfers.json', 'w', encoding='utf-8') as f:
    json.dump(edges_data, f, indent=2)

print(f"Generated {len(final_stations)} stations and {len(final_edges)} edges.")

import json

# Load stations
with open('stations_with_transfers.json', 'r', encoding='utf-8') as f:
    stations = json.load(f)

# Load edges
with open('edges_with_transfers.json', 'r', encoding='utf-8') as f:
    edges_data = json.load(f)
edges = edges_data['connections']

# Filter stations to only keep U-Bahn nodes
u_stations = [s for s in stations if s['id'].startswith('U_')]

# Filter neighbors inside the kept stations
for s in u_stations:
    s['neighbors'] = [n for n in s.get('neighbors', []) if n['to'].startswith('U_')]

# Filter edges to only keep U-Bahn connections
u_edges = [e for e in edges if e['from_id'].startswith('U_') and e['to_id'].startswith('U_')]

edges_data['connections'] = u_edges
edges_data['total_connections'] = len(u_edges)

# Write back
with open('stations_with_transfers.json', 'w', encoding='utf-8') as f:
    json.dump(u_stations, f, indent=2)

with open('edges_with_transfers.json', 'w', encoding='utf-8') as f:
    json.dump(edges_data, f, indent=2)

print(f"Filtered to {len(u_stations)} U-Bahn stations and {len(u_edges)} U-Bahn edges.")

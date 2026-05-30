import json
from pathlib import Path

base = Path(__file__).resolve().parent

def load_stations(path: Path):
    data = json.loads(path.read_text(encoding='utf-8'))
    if isinstance(data, list):
        return data
    for key in ('stations','data','features'):
        if isinstance(data.get(key), list):
            return data.get(key)
    return []

def load_edges(path: Path):
    data = json.loads(path.read_text(encoding='utf-8'))
    if isinstance(data, list):
        return data
    for key in ('connections','edges','data','features'):
        if isinstance(data.get(key), list):
            return data.get(key)
    return []

stations = load_stations(base / 'stations_with_transfers.json')
edges = load_edges(base / 'edges_with_transfers.json')

station_ids = {str(s.get('id','')).strip() for s in stations if s.get('id')}

refs = set()
for e in edges:
    for k in ('from_id','from','source'):
        if e.get(k):
            refs.add(str(e.get(k)).strip())
            break
    for k in ('to_id','to','target'):
        if e.get(k):
            refs.add(str(e.get(k)).strip())
            break

missing = sorted(x for x in refs if x and x not in station_ids)

print('stations_count:', len(stations))
print('edges_count:', len(edges))
print('unique_station_refs_in_edges:', len(refs))
print('missing_station_ids_count:', len(missing))
if missing:
    print('\nMissing IDs referenced by edges (sample up to 50):')
    for m in missing[:50]:
        print('-', m)
else:
    print('\nNo missing station IDs referenced by edges.')

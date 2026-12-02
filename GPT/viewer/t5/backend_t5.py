# === T5 3D SCIENTIFIC VISUALIZATION EXTENSION (Manus 2026-12-03) ===
# This block is inserted before the IC viewer extension. It keeps the original
# /api/snapshot/<index> endpoint unchanged and adds a full-data endpoint plus
# metadata. All values are read-only from the SWIFT HDF5 snapshots.
import base64 as _b64

SNAPSHOT_DT = float(os.environ.get('SWIFT_SNAPSHOT_DT', '3600'))
ORIGIN_SPLIT = int(os.environ.get('SWIFT_ORIGIN_SPLIT', '101131'))
MATERIAL_LABELS = {
    400: 'forsterite (mantle EOS)',
    402: 'Fe85Si15 (core EOS)',
}


def _unit_length(h5):
    header = h5.get('Header')
    if header is not None and 'Unit length in cgs (U_L)' in header.attrs:
        return float(np.asarray(header.attrs['Unit length in cgs (U_L)']).reshape(-1)[0])
    units = h5.get('Units')
    if units is not None and 'Unit length in cgs (U_L)' in units.attrs:
        return float(np.asarray(units.attrs['Unit length in cgs (U_L)']).reshape(-1)[0])
    return 1.0


def _b64_f32(array):
    return _b64.b64encode(np.ascontiguousarray(array, dtype=np.float32).tobytes()).decode('ascii')


def _b64_i32(array):
    return _b64.b64encode(np.ascontiguousarray(array, dtype=np.int32).tobytes()).decode('ascii')


def _field(group, names):
    dataset = find_dataset(group, names)
    return None if dataset is None else np.asarray(dataset)


def _snapshot_time(h5, index):
    header = h5.get('Header')
    if header is not None:
        for key in ('Time', 'time', 'SimulationTime'):
            if key in header.attrs:
                return float(np.asarray(header.attrs[key]).reshape(-1)[0])
    return float(index) * SNAPSHOT_DT


def read_snapshot_full(path, index=0, max_points=120000):
    with h5py.File(path, 'r') as h5:
        group = h5['PartType0'] if 'PartType0' in h5 else h5
        coords_ds = find_dataset(group, ['Coordinates'])
        if coords_ds is None:
            raise ValueError('HDF5에서 Coordinates 데이터셋을 찾지 못했습니다.')
        coords = np.asarray(coords_ds, dtype=np.float32)
        if coords.ndim != 2 or coords.shape[1] != 3:
            raise ValueError(f'Coordinates 배열 모양 오류: {coords.shape}')

        total = len(coords)
        density = _field(group, ['Densities', 'Density'])
        internal_energy = _field(group, ['InternalEnergies', 'InternalEnergy'])
        material = _field(group, ['MaterialIDs', 'MaterialID'])
        particle_id = _field(group, ['ParticleIDs', 'ParticleID'])
        if density is None or internal_energy is None or material is None or particle_id is None:
            raise ValueError('T5 full view requires Densities, InternalEnergies, MaterialIDs, ParticleIDs')

        density = np.asarray(density, dtype=np.float32).reshape(-1)
        internal_energy = np.asarray(internal_energy, dtype=np.float32).reshape(-1)
        material = np.asarray(material, dtype=np.int32).reshape(-1)
        particle_id = np.asarray(particle_id, dtype=np.uint64).reshape(-1)
        if not (len(density) == len(internal_energy) == len(material) == len(particle_id) == total):
            raise ValueError('HDF5 field length mismatch')

        # Center the full coordinate array before sampling. This preserves the
        # same camera-frame convention as the original positions-only API.
        coords = (coords - np.mean(coords, axis=0, keepdims=True)) * (_unit_length(h5) / 6.3710e8)

        indices = np.arange(total, dtype=np.int64)
        if total > max_points:
            indices = np.linspace(0, total - 1, max_points, dtype=np.int64)
        coords = coords[indices]
        density = density[indices] * 1e3       # code -> g/cm^3
        internal_energy = internal_energy[indices] * 1e16  # code -> erg/g
        material = material[indices]
        particle_id = particle_id[indices]
        origin = (particle_id >= ORIGIN_SPLIT).astype(np.int32)

        finite = np.isfinite(coords).all(axis=1) & np.isfinite(density) & np.isfinite(internal_energy)
        coords = coords[finite]
        density = density[finite]
        internal_energy = internal_energy[finite]
        material = material[finite]
        origin = origin[finite]

        return {
            'file': Path(path).name,
            'count': int(len(coords)),
            'total': int(total),
            'time': _snapshot_time(h5, index),
            'positions_b64': _b64_f32(coords.reshape(-1)),
            'density_b64': _b64_f32(density),
            'internal_energy_b64': _b64_f32(internal_energy),
            'material_id_b64': _b64_i32(material),
            'origin_b64': _b64_i32(origin),
            'unit': 'Earth radii (approx.)',
            'density_unit': 'g/cm3',
            'ie_unit': 'erg/g',
            'origin_split': ORIGIN_SPLIT,
        }


_META_CACHE = {'key': None, 'value': None}


def _scan_meta():
    files = snapshot_files()
    density_min = density_max = None
    ie_min = ie_max = None
    counts = []
    times = []
    material_counts = {}
    origin_counts = {}
    particle_id_range = None
    temperature_available = False
    entropy_available = False

    for index, path in enumerate(files):
        with h5py.File(path, 'r') as h5:
            group = h5['PartType0'] if 'PartType0' in h5 else h5
            coords_ds = find_dataset(group, ['Coordinates'])
            counts.append(int(coords_ds.shape[0]) if coords_ds is not None else 0)
            times.append(_snapshot_time(h5, index))

            density = _field(group, ['Densities', 'Density'])
            if density is not None:
                density = np.asarray(density, dtype=np.float64) * 1e3
                density_min = float(np.min(density)) if density_min is None else min(density_min, float(np.min(density)))
                density_max = float(np.max(density)) if density_max is None else max(density_max, float(np.max(density)))

            internal_energy = _field(group, ['InternalEnergies', 'InternalEnergy'])
            if internal_energy is not None:
                internal_energy = np.asarray(internal_energy, dtype=np.float64) * 1e16
                ie_min = float(np.min(internal_energy)) if ie_min is None else min(ie_min, float(np.min(internal_energy)))
                ie_max = float(np.max(internal_energy)) if ie_max is None else max(ie_max, float(np.max(internal_energy)))

            if index == 0:
                material = _field(group, ['MaterialIDs', 'MaterialID'])
                if material is not None:
                    unique, counts_m = np.unique(np.asarray(material, dtype=np.int32), return_counts=True)
                    material_counts = {int(a): int(b) for a, b in zip(unique, counts_m)}
                particle_id = _field(group, ['ParticleIDs', 'ParticleID'])
                if particle_id is not None:
                    particle_id = np.asarray(particle_id, dtype=np.uint64)
                    origin_counts = {
                        'target': int((particle_id < ORIGIN_SPLIT).sum()),
                        'impactor': int((particle_id >= ORIGIN_SPLIT).sum()),
                    }
                    particle_id_range = [int(particle_id.min()), int(particle_id.max())]
                temperature = _field(group, ['Temperatures', 'Temperature'])
                temperature_available = temperature is not None
                entropy = _field(group, ['Entropies', 'Entropy'])
                if entropy is not None:
                    entropy_available = bool(np.any(np.asarray(entropy) != 0))

    return {
        'count': len(files),
        'snapshots': [Path(p).name for p in files],
        'delta_time': SNAPSHOT_DT,
        'times': times,
        'counts': counts,
        'density_min': density_min,
        'density_max': density_max,
        'ie_min': ie_min,
        'ie_max': ie_max,
        'material_counts': material_counts,
        'material_labels': {str(k): v for k, v in MATERIAL_LABELS.items()},
        'origin_counts': origin_counts,
        'origin_split': ORIGIN_SPLIT,
        'particle_id_range': particle_id_range,
        'temperature_available': bool(temperature_available),
        'entropy_available': bool(entropy_available),
        'density_unit': 'g/cm3',
        'ie_unit': 'erg/g',
        'note': 'MaterialID is EOS material, not origin. No temperature field; Internal Energy is specific internal energy.',
    }


def snapshot_meta():
    files = snapshot_files()
    key = tuple((p, os.path.getmtime(p)) for p in files)
    if _META_CACHE['key'] == key:
        return _META_CACHE['value']
    value = _scan_meta()
    _META_CACHE['key'] = key
    _META_CACHE['value'] = value
    return value


@app.get('/api/snapshot/meta')
def api_snapshot_meta():
    try:
        return jsonify(snapshot_meta())
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/api/snapshot/<int:index>/full')
def api_snapshot_full(index):
    files = snapshot_files()
    if index < 0 or index >= len(files):
        abort(404)
    try:
        data = read_snapshot_full(files[index], index)
        meta = snapshot_meta()
        if index < len(meta['times']):
            data['time'] = meta['times'][index]
        data['density_min'] = meta['density_min']
        data['density_max'] = meta['density_max']
        data['ie_min'] = meta['ie_min']
        data['ie_max'] = meta['ie_max']
        data['material_labels'] = meta['material_labels']
        data['origin_counts'] = meta['origin_counts']
        data['temperature_available'] = meta['temperature_available']
        data['entropy_available'] = meta['entropy_available']
        return jsonify(data)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

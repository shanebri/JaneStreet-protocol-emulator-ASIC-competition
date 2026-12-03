"""Verify the committed engine-link release and optionally export its layout."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from check_signoff import REQUIRED_CORNERS, check_metrics


ROOT = Path(__file__).resolve().parents[2]
LAYOUT = ('info.yaml', 'tt_um_shanebri_top.gds', 'tt_um_shanebri_top.lef',
          'tt_um_shanebri_top.v', 'tt_um_shanebri_top.sdc')
PHYSICAL_METRICS = (
    'route__drc_errors', 'route__antenna_violation__count', 'magic__drc_error__count',
    'magic__illegal_overlap__count', 'design__lvs_device_difference__count',
    'design__lvs_net_difference__count', 'design__lvs_property_fail__count',
    'design__lvs_error__count', 'design__lvs_unmatched_device__count',
    'design__lvs_unmatched_net__count', 'design__lvs_unmatched_pin__count',
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def test_results(data, count):
    tree = ET.fromstring(data)
    cases = tree.findall('.//testcase')
    identities = {(case.get('classname', ''), case.get('name')) for case in cases}
    return (len(cases) == count and len(identities) == count and all(name for _, name in identities)
            and not any(tree.findall('.//' + kind) for kind in ('error', 'failure', 'skipped')))


def verify(release_dir, output):
    manifest = json.loads((release_dir / 'manifest.json').read_bytes())
    require(manifest['status'] == 'active' and manifest['schema_version'] == 1, 'Invalid release record')
    require(manifest['clock_period_ns'] == 20 and manifest['synthesis_parameters'] == {'ENABLE_ENGINE_LINK': 1},
            'Unexpected released clock or link configuration')
    reference = manifest['fixed_release']
    require(reference['source_commit'] == 'bb7c5ef3c54a7ae2733bbfae82aa940016375007'
            and reference['ci_run'] == 40938542430, 'The fixed CI budget reference changed')
    reference_bytes = (ROOT / reference['state_path']).read_bytes()
    require(digest(reference_bytes) == reference['state_sha256'], 'Fixed CI state hash mismatch')
    reference_metrics = json.loads(reference_bytes)['metrics']
    archive = release_dir / manifest['archive']
    require(digest(archive.read_bytes()) == manifest['archive_sha256'], 'Archive hash mismatch')
    hashes = manifest['files_sha256']
    with ZipFile(archive) as bundle:
        read = bundle.read
        require(sorted(bundle.namelist()) == sorted(hashes), 'Archive inventory mismatch')
        for name, expected in hashes.items():
            data = read(name)
            require(digest(data) == expected, f'Hash mismatch for {name}')
            if name.startswith('source/'):
                checkout = ROOT / name.removeprefix('source/')
                require(checkout.read_bytes().replace(b'\r\n', b'\n') == data.replace(b'\r\n', b'\n'),
                        f'Qualified source differs from checkout: {checkout}')

        state = json.loads(read('evidence/extracted_state.json'))['metrics']
        final = json.loads(read('evidence/final_metrics.json'))
        require(not check_metrics(state) and not check_metrics(final), 'Strict extracted checks failed')
        require(all(type(final.get(key)) in (int, float) and final[key] == 0 for key in PHYSICAL_METRICS),
                'Final DRC, antenna or LVS evidence failed')
        for corner in REQUIRED_CORNERS:
            for check in ('setup', 'hold'):
                key = f'timing__{check}__ws__corner:{corner}'
                floor = manifest['approved_floors_ns'][corner][check]
                require(floor == reference_metrics[key], f'Approved floor differs from CI at {corner} {check}')
                require(state[key] == final[key] == manifest['slack_ns'][corner][check] and state[key] >= floor,
                        f'Approved budget check failed at {corner} {check}')

        receipt = json.loads(read('evidence/qualification.json'))
        require(receipt['status'] == 'complete' and all(receipt['checks'][key] == 'pass' for key in
                ('strict_metrics', 'native_routing_drc_antenna', 'independent_gds_lvs', 'final_view_identity',
                 'pin_geometry', 'route_acceptance')), 'Incomplete combined qualification')
        for name, suffix in manifest['qualification_bindings'].items():
            measured = [val for path, val in receipt['sha256'].items() if path.endswith(suffix)]
            require(measured == [hashes[name]], f'Qualification binding failed for {name}')
        gate = json.loads(read('evidence/gates_proof.json'))
        precheck = json.loads(read('evidence/precheck_proof.json'))
        for name, proof, count, report in (
                ('gate_tests', gate, 42, 'gates'), ('tt_precheck', precheck, 9, 'precheck')):
            check = receipt['checks'][name]
            require(check['status'] == 'pass' and check['tests'] == proof['tests'] == count
                    and proof['status'] == 'complete' and check['proof_sha256'] == hashes[f'evidence/{report}_proof.json']
                    and proof['results_sha256'] == hashes[f'evidence/{report}.xml']
                    and test_results(read(f'evidence/{report}.xml'), count), f'Invalid {name} proof')
        require(gate['netlist_sha256'] == hashes['layout/tt_um_shanebri_top.v'], 'Gate netlist differs')
        for kind, extension in (('gds', 'gds'), ('lef', 'lef'), ('nl', 'v')):
            require(precheck['inputs'][kind]['sha256'] == hashes[f'layout/tt_um_shanebri_top.{extension}'],
                    f'Precheck input differs: {kind}')
        route = json.loads(read('evidence/route_acceptance.json'))
        replay = json.loads(read('evidence/replay.json'))
        modes = {(s['corner'], s['mode']) for s in replay['sessions']}
        require(route['status'] == replay['status'] == 'complete' and len(replay['sessions']) == 9
                and modes == {(corner, mode) for corner in REQUIRED_CORNERS
                              for mode in ('baseline', 'operational', 'reset_active')}, 'Incomplete STA coverage')
        clock = json.loads(read('evidence/clock_audit.json'))
        cells = re.findall(rb'\bsg13cmos5l_\w+\s+(\S+)\s*\((.*?)\);',
                           read('layout/tt_um_shanebri_top.v'), re.S)
        sinks = {(name.decode().lstrip('\\'), 'CLK') for name, body in cells if re.search(rb'\.CLK\s*\(', body)}
        require(sinks == {tuple(pin) for pin in clock['clock_sinks']}
                and clock['topology']['clock_sink_count'] == len(sinks)
                and clock['topology']['clock_buffer_outputs_above8'] == 0, 'Clock-sink audit mismatch')

        if output is not None:
            output.mkdir(parents=True, exist_ok=False)
            for name in LAYOUT:
                (output / name).write_bytes(read(f'layout/{name}'))
    print(f"Verified {manifest['release']}: six approved floors, exact GDS, 42 gate tests and nine prechecks")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release', type=Path)
    parser.add_argument('--extract-layout', type=Path)
    args = parser.parse_args()
    verify(args.release, args.extract_layout)

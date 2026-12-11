"""Verify the committed 64-word IMEM release and optionally export its layout."""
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
RELEASE = 'imem64-20261209'
PARAMETERS = {'ENABLE_ENGINE_LINK': 1, 'IMEM_ADDR_W': 6}
PARENT = 'releases/engine-link-20261202/manifest.json'
TOP = 'tt_um_shanebri_top'
QUALIFIED_SHA256 = {
    f'layout/{TOP}.gds': '11f440b10c2c8410b800d3f10d3bfef77af41248de167f2b544222c857571a56',
    f'layout/{TOP}.lef': '750cc8000ace4446dc35d269b358d0ea5b57063cd73120d5d737205625d05b54',
    f'layout/{TOP}.v': 'fe6faacc2a9298a7c56d61d688cfed68784533f5d7b913510808c9f354cef296',
    'evidence/extracted_state.json': '18952fdb446309e666094ca56c5468f6517a97bf11c926b7ee8d8b87ed1301a3',
}
BINDINGS = {
    f'layout/{TOP}.gds': f'/final/gds/{TOP}.gds',
    f'layout/{TOP}.v': f'/final/nl/{TOP}.nl.v',
    f'layout/{TOP}.lef': f'/final/lef/{TOP}.lef',
    f'layout/{TOP}.sdc': f'/final/sdc/{TOP}.sdc',
    f'implementation/{TOP}.nom.spef': f'/final/spef/nom/{TOP}.nom.spef',
    'evidence/extracted_state.json': '/21-openroad-stapostpnr/state_out.json',
    'evidence/extraction_config.json': '/09-magic-spiceextraction/config.json',
    'evidence/extraction_input.json': '/09-magic-spiceextraction/state_in.json',
    'evidence/final_metrics.json': '/final/metrics.json',
    'evidence/resolved_config.json': '/accepted_view/resolved.json',
    'evidence/route_acceptance.json': '/00-pio-routeacceptance/qualification/manifest.json',
}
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
    require(manifest['status'] == 'active' and manifest['schema_version'] == 1
            and manifest['release'] == RELEASE and manifest['approval_date'] == '2026-12-09',
            'Invalid release record')
    require(manifest['clock_period_ns'] == 20 and manifest['synthesis_parameters'] == PARAMETERS,
            'Unexpected released clock or synthesis configuration')
    parent = json.loads((ROOT / PARENT).read_bytes())
    require(manifest['prior_qualified_parent'] == {
        'manifest_path': PARENT,
        'gds_sha256': parent['files_sha256'][f'layout/{TOP}.gds'],
    }, 'Unexpected prior qualified parent')
    reference = manifest['fixed_release']
    require(reference == parent['fixed_release']
            and manifest['approved_floors_ns'] == parent['approved_floors_ns'],
            'Approved CI timing budget changed')
    require(reference['source_commit'] == 'bb7c5ef3c54a7ae2733bbfae82aa940016375007'
            and reference['ci_run'] == 40938542430, 'The fixed CI budget reference changed')
    reference_bytes = (ROOT / reference['state_path']).read_bytes()
    require(digest(reference_bytes) == reference['state_sha256'], 'Fixed CI state hash mismatch')
    reference_metrics = json.loads(reference_bytes)['metrics']
    archive = release_dir / manifest['archive']
    require(digest(archive.read_bytes()) == manifest['archive_sha256'], 'Archive hash mismatch')
    hashes = manifest['files_sha256']
    require(all(hashes.get(name) == expected for name, expected in QUALIFIED_SHA256.items()),
            'Approved repair_06 artifact hash mismatch')
    require(manifest['qualification_bindings'] == BINDINGS, 'Qualification bindings changed')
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

        source_files = {'info.yaml'} | {path.relative_to(ROOT).as_posix()
                                       for path in (ROOT / 'src').rglob('*') if path.is_file()}
        require({name.removeprefix('source/') for name in hashes if name.startswith('source/')}
                == source_files, 'Incomplete source snapshot')
        require(read('layout/info.yaml') == read('source/info.yaml'), 'Submission info.yaml differs')
        inputs = json.loads(read('evidence/synthesis_inputs.json'))
        require(inputs['link'] is True and inputs['imem_addr_w'] == 6
                and {name for name in inputs['sha256'] if name.startswith('src/')}
                == source_files - {'info.yaml'}
                and all(inputs['sha256'][name] == hashes[f'source/{name}']
                        for name in source_files - {'info.yaml'}), 'Synthesis input receipt mismatch')
        config = json.loads(read('evidence/resolved_config.json'))
        require(sorted(config['SYNTH_PARAMETERS']) == [f'{key}={value}' for key, value in PARAMETERS.items()],
                'Resolved synthesis parameters differ')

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
                ('gate_tests', gate, 49, 'gates'), ('tt_precheck', precheck, 9, 'precheck')):
            check = receipt['checks'][name]
            require(check['status'] == 'pass' and check['tests'] == proof['tests'] == count
                    and proof['status'] == 'complete' and check['proof_sha256'] == hashes[f'evidence/{report}_proof.json']
                    and proof['results_sha256'] == hashes[f'evidence/{report}.xml']
                    and test_results(read(f'evidence/{report}.xml'), count), f'Invalid {name} proof')
        require(gate['netlist_sha256'] == hashes['layout/tt_um_shanebri_top.v'], 'Gate netlist differs')
        for kind, extension in (('gds', 'gds'), ('lef', 'lef'), ('nl', 'v')):
            require(precheck['inputs'][kind]['sha256'] == hashes[f'layout/tt_um_shanebri_top.{extension}'],
                    f'Precheck input differs: {kind}')
        lvs = json.loads(read('evidence/lvs_metrics.json'))
        lvs_inputs = json.loads(read('evidence/lvs_inputs.json'))
        require(lvs_inputs == {kind: hashes[f'layout/{TOP}.{extension}']
                               for kind, extension in (('gds', 'gds'), ('lef', 'lef'), ('nl', 'v'))},
                'Independent LVS input differs')
        require(all(type(lvs.get(key)) in (int, float) and lvs[key] == 0
                    for key in PHYSICAL_METRICS if key.startswith('design__lvs_')),
                'Independent exact-GDS LVS evidence failed')
        route = json.loads(read('evidence/route_acceptance.json'))
        replay = json.loads(read('evidence/replay.json'))
        modes = {(s['corner'], s['mode']) for s in replay['sessions']}
        require(route['status'] == replay['status'] == 'complete' and len(replay['sessions']) == 9
                and modes == {(corner, mode) for corner in REQUIRED_CORNERS
                              for mode in ('baseline', 'operational', 'reset_active')}, 'Incomplete STA coverage')
        require(replay['reset_active'] is True and replay['reference'] is False,
                'Unexpected replay configuration')
        for member, basename in (
                (f'layout/{TOP}.v', f'{TOP}.nl.v'),
                (f'layout/{TOP}.sdc', f'{TOP}.sdc'),
                (f'implementation/{TOP}.nom.spef', f'{TOP}.nom.spef'),
                ('evidence/report_io_paths.tcl', 'report_io_paths.tcl')):
            measured = [value for path, value in replay['sha256'].items() if Path(path).name == basename]
            require(measured == [hashes[member]], f'Replay input differs: {member}')
        clock = json.loads(read('evidence/clock_audit.json'))
        cells = re.findall(rb'\bsg13cmos5l_\w+\s+(\S+)\s*\((.*?)\);',
                           read('layout/tt_um_shanebri_top.v'), re.S)
        sinks = {(name.decode().lstrip('\\'), 'CLK') for name, body in cells if re.search(rb'\.CLK\s*\(', body)}
        require(sinks and sinks == {tuple(pin) for pin in clock['clock_sinks']}
                and clock['topology']['clock_sink_count'] == len(sinks)
                and clock['topology']['clock_buffer_outputs_above8'] == 0, 'Clock-sink audit mismatch')

        if output is not None:
            output.mkdir(parents=True, exist_ok=False)
            for name in LAYOUT:
                (output / name).write_bytes(read(f'layout/{name}'))
    print(f"Verified {manifest['release']}: six approved floors, exact GDS, 49 gate tests and nine prechecks")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release', type=Path)
    parser.add_argument('--extract-layout', type=Path)
    args = parser.parse_args()
    verify(args.release, args.extract_layout)

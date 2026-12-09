"""Summarize retained IMEM feasibility evidence without rounding slack values."""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from check_signoff import REQUIRED_CORNERS, check_metrics, find_state
from closure_collect import nominal_view
from imem_repair import FLOORS, floor_gaps, retained_view
from imem_trial import sha

AREA = 'design__instance__area__stdcell'
AREA_KEY = 'standard_cell_area_um2'


def artifact(path):
    path = Path(path)
    return {'path': str(path), 'sha256': sha(path)}


def read(path):
    return json.loads(path.read_text())


def measure(run):
    state_path = find_state(run)
    state = read(state_path)
    metrics = state['metrics']
    corners = {}
    for corner in REQUIRED_CORNERS:
        timing = {f'{check}_{suffix}': metrics[f'timing__{check}__{suffix}__corner:{corner}']
                  for check in ('setup', 'hold') for suffix in ('ws', 'tns')}
        counts = dict(
            **{f'{check}_violations': metrics[f'timing__{check}_vio__count__corner:{corner}']
               for check in ('setup', 'hold')},
            **{f'{kind}_violations': metrics[f'design__max_{kind}_violation__count__corner:{corner}']
               for kind in ('slew', 'cap', 'fanout')},
            annotation_gaps=metrics[f'timing__unannotated_net_filtered__count__corner:{corner}'],
        )
        corners[corner] = dict(**timing, **counts)
    artifacts = {kind: artifact(retained_view(run, state[key])) for kind, key in
                 (('netlist', 'nl'), ('odb', 'odb'), ('sdc', 'sdc'))}
    artifacts.update(state=artifact(state_path), spef=artifact(retained_view(run, nominal_view(state['spef']))),
                     gds=None, lef=None)
    return dict(artifacts=artifacts, corners=corners, margins_above_floor_ns=floor_gaps(metrics),
                strict_failures=check_metrics(metrics), standard_cell_area_um2=metrics[AREA],
                antenna_violating_nets=metrics.get('antenna__violating__nets'),
                antenna_violating_pins=metrics.get('antenna__violating__pins'),
                routing_drc_errors=metrics.get('route__drc_errors'))


def iteration(root):
    results = {}
    for variant in ('eco', 'control'):
        folder = root / variant
        result = {'log': str(root / f'{variant}.log')}
        inputs = folder / 'inputs.json'
        if inputs.is_file():
            result['input_receipt'] = artifact(inputs)
        recipe = folder / 'recipe.json'
        if recipe.is_file():
            ops = read(recipe)
            result.update(recipe=artifact(recipe), resized=sum(op['kind'] == 'size' for op in ops),
                          buffered_roots=sum(op['kind'] == 'buffer' for op in ops))
        audits = list(folder.glob('run/*-openroad-imemeco/eco_audit.json'))
        if audits:
            result.update(placement_audit=artifact(audits[0]), buffers=read(audits[0])['added_buffers'])
        final_audit = folder / 'routed_audit.json'
        if final_audit.is_file():
            result.update(routed_audit=artifact(final_audit),
                          final_drt_diodes=read(final_audit)['final_drt_diodes'],
                          native_routing_diode_count=len(read(final_audit)['routing_diodes']))
        if list((folder / 'run').glob('*-openroad-stapostpnr/state_out.json')):
            result.update(measure(folder / 'run'))
        results[variant] = result
    if all(AREA_KEY in result for result in results.values()):
        results['area_delta_um2'] = results['eco'][AREA_KEY] - results['control'][AREA_KEY]
        provenance = read(root / 'eco/inputs.json')['source']
        source = next(Path(path) for path in provenance if path.endswith('/state_out.json'))
        parent = read(source)['metrics']
        results['area_delta_vs_parent_um2'] = results['eco'][AREA_KEY] - parent[AREA]
        results['eco_minus_control_ns'] = {
            corner: {check: results['eco']['corners'][corner][f'{check}_ws']
                     - results['control']['corners'][corner][f'{check}_ws']
                     for check in ('setup', 'hold')} for corner in REQUIRED_CORNERS}
        results['eco_minus_parent_ns'] = {
            corner: {check: results['eco']['corners'][corner][f'{check}_ws']
                     - parent[f'timing__{check}__ws__corner:{corner}']
                     for check in ('setup', 'hold')} for corner in REQUIRED_CORNERS}
        results['eco_vs_parent'] = {
            corner: {check: 'tie' if abs(delta) <= 0.000001 else
                     'improved' if delta > 0 else 'regressed'
                     for check, delta in checks.items()}
            for corner, checks in results['eco_minus_parent_ns'].items()}
    return {'directory': str(root), **results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--retained', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--iteration', action='append', default=[], type=Path)
    parser.add_argument('--setup-attempt', action='append', default=[], type=Path)
    parser.add_argument('--finished', type=Path)
    parser.add_argument('--selected-run', type=Path)
    parser.add_argument('--qualification', type=Path)
    parser.add_argument('--lvs-proof', type=Path)
    parser.add_argument('--gate-proof', type=Path)
    parser.add_argument('--precheck-proof', type=Path)
    parser.add_argument('--finalization-proof', type=Path)
    parser.add_argument('--issue', action='append', default=[])
    parser.add_argument('--execution-note', action='append', default=[])
    args = parser.parse_args()
    inputs = {}
    for name in ('candidate_diag02', 'control'):
        origin = args.retained / name
        inputs[name] = dict(measure(origin / 'run'), build_receipt=artifact(origin / 'inputs.json'),
                            config=artifact(origin / 'run/resolved.json'))
    config = read(args.retained / 'candidate_diag02/run/resolved.json')
    inputs['signoff_models'] = {
        'liberty': {corner: [artifact(path) for path in config['CELL_LIBS'][corner]]
                    for corner in REQUIRED_CORNERS},
        'extraction': {corner: artifact(path) for corner, path in config['RCX_RULESETS'].items()},
        'pin_template': artifact(config['FP_DEF_TEMPLATE']),
    }
    inputs['toolchain'] = {
        'librelane': '3.1.0.dev3',
        'openroad_commit': 'dcf36133a369abc8f3c5e5738cd4d82e4903c0e0',
        'pdk_root': '/home/shane/eda/pdk-2bbec755',
        'flake_lock': artifact('/home/shane/eda/librelane-3.1.0.dev3/flake.lock'),
        'environment': 'Existing pinned Nix devshell closure, sourced directly after Nix daemon access failed',
    }
    iterations = [iteration(path) for path in args.iteration]
    final = next((item['eco']['artifacts'].copy() for item in reversed(iterations)
                  if 'artifacts' in item['eco']), inputs['candidate_diag02']['artifacts'].copy())
    if args.selected_run:
        final = measure(args.selected_run)['artifacts']
    if args.finished:
        for kind in ('gds', 'lef'):
            views = list((args.finished / 'native_gds/final' / kind).glob('*.' + kind))
            if len(views) == 1:
                final[kind] = artifact(views[0])
    qualification = {'status': 'in progress' if args.finished else 'not run'}
    if args.finished:
        native = args.finished / 'native_gds'
        route = args.finished / 'accepted_view/00-pio-routeacceptance'
        manifest = route / 'qualification/manifest.json'
        replay = route / 'qualification/replay/manifest.json'
        clock = route / 'qualification/clock_audit.json'
        if manifest.is_file() and replay.is_file() and clock.is_file():
            qualification.update(
                route_acceptance_status=read(manifest)['status'],
                route_acceptance_manifest=artifact(manifest),
                independent_sta_sessions=len(read(replay)['sessions']),
                independent_sta_manifest=artifact(replay),
                clock_sink_count=read(clock)['topology']['clock_sink_count'],
                clock_report=artifact(clock), route_acceptance_log=str(route / 'qualification.log'))
        metrics = native / 'final/metrics.json'
        checks = ('route__drc_errors', 'route__antenna_violation__count', 'magic__drc_error__count',
                  'magic__illegal_overlap__count', 'design__lvs_device_difference__count',
                  'design__lvs_net_difference__count', 'design__lvs_property_fail__count',
                  'design__lvs_error__count', 'design__lvs_unmatched_device__count',
                  'design__lvs_unmatched_net__count', 'design__lvs_unmatched_pin__count')
        if metrics.is_file():
            data = read(metrics)
            qualification.update(native_metrics={key: data.get(key) for key in checks},
                                 native_metrics_artifact=artifact(metrics),
                                 native_flow_log=str(native / 'flow.log'),
                                 native_check_logs={check: [str(path) for path in native.glob(pattern)]
                                                    for check, pattern in (
                                                        ('magic_drc', '*-magic-drc/*.log'),
                                                        ('magic_gds_extraction', '*-magic-spiceextraction/*.log'),
                                                        ('actual_gds_lvs', '*-netgen-lvs/*.log'))})
    if args.finalization_proof:
        proof = args.finalization_proof
        audit = read(proof)
        qualification['strict_route_finalization'] = dict(
            status=audit['status'], final_drt_added_diodes=audit['added_antenna_diodes'],
            unchanged_connectivity_and_placement=audit['connectivity_cells_and_placement_unchanged'],
            inter_net_contact_groups=len(audit['wire_contact_groups']),
            report=artifact(proof), log=str(proof.with_suffix('.log')))
    if args.lvs_proof:
        root = args.lvs_proof
        report = root / 'run/final/metrics.json'
        metrics = {name: value for name, value in read(report).items()
                   if name.startswith('design__lvs_') and name.endswith('__count')}
        passed = len(metrics) == 7 and all(value == 0 for value in metrics.values())
        qualification['parallel_actual_gds_lvs'] = dict(
            status='pass' if passed else 'fail', metrics=metrics, report=artifact(report),
            streamed_inputs=artifact(root / 'inputs.json'), log=str(root.with_suffix('.log')))
    if args.qualification:
        manifest = args.qualification / 'manifest.json'
        if manifest.is_file():
            qualification.update(read(manifest), log_directory=str(args.qualification))
    for check, key, supplied_proof in (('precheck', 'tt_precheck', args.precheck_proof),
                                        ('gate', 'gate_tests', args.gate_proof)):
        relative = 'precheck/reports/results.xml' if check == 'precheck' else 'test/results.xml'
        log_name = 'precheck.log' if check == 'precheck' else 'gate_tests.log'
        proof = qualification.get('checks', {}).get(key, {}).get('proof')
        proof_path = Path(proof) if proof else supplied_proof
        if proof_path and proof_path.is_file() and read(proof_path).get('results'):
            report = Path(read(proof_path)['results'])
            log = proof_path.with_name(log_name)
        elif args.qualification:
            report = args.qualification / relative
            log = args.qualification / log_name
        else:
            continue
        if report.is_file():
            cases = ET.parse(report).findall('.//testcase')
            counts = {kind: sum(case.find(kind) is not None for case in cases)
                      for kind in ('failure', 'error', 'skipped')}
            qualification[check] = dict(**counts, passed=len(cases) - sum(counts.values()),
                                        xml=artifact(report), log=str(log))
            if proof_path:
                qualification[check]['receipt'] = artifact(proof_path)
    setup_attempts = [dict(directory=str(path), status='stopped before routing',
                           logs={variant: str(path / f'{variant}.log') for variant in ('eco', 'control')})
                      for path in args.setup_attempt]
    decision = 'locally qualified' if qualification['status'] == 'complete' else 'qualification pending'
    summary = dict(owner='Codex', decision=decision, task='64-word IMEM physical ECO and qualification',
                   requested_base='245fde8', checkout='9842627a3170d395422a67133c686e5d2782e451',
                   floors_ns={corner: dict(zip(('setup', 'hold'), values, strict=True))
                              for corner, values in FLOORS.items()},
                   inputs=inputs, iterations=iterations, setup_attempts=setup_attempts,
                   final_artifacts=final, final_sdc_matches_initial_candidate=(
                       final['sdc']['sha256'] == inputs['candidate_diag02']['artifacts']['sdc']['sha256']),
                   qualification=qualification, execution_notes=args.execution_note,
                   open_issues=args.issue)
    temporary = args.out.with_suffix('.tmp')
    temporary.write_text(json.dumps(summary, indent=2) + '\n')
    temporary.replace(args.out)


if __name__ == '__main__':
    main()

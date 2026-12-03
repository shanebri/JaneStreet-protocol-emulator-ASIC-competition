"""Screen, route and qualify physical ECOs on the retained engine-link design."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import subprocess

from check_signoff import REQUIRED_CORNERS, check_metrics, find_state
from closure_collect import nominal_view
from closure_trial import validate_config
from diagnose_cones import paths
from engine_link_trial import sha, write_json
from audit_nor_trial import INSTANCE, PORT, audit_models

ROOT = Path(__file__).resolve().parents[2]
PINS = re.compile(r'^\s*\d+\s+([\d.]+)\s+[\d.]+\s+([\d.]+)\s+[\d.]+\s+[v^]\s+(\S+)/(?:X|Y)\s+\((sg13cmos5l_\w+)\)', re.M)


def plan(report, models, sizes):
    scores = defaultdict(float)
    loads = {}
    for path in paths(report.read_text()):
        if path['slack'] >= 0.55:
            continue
        for cap, delay, cell, master in PINS.findall(path['text'].split('data arrival time')[0]):
            if float(delay) < 0.32:
                continue
            stronger = re.sub(r'_1$', '_4' if master == 'sg13cmos5l_buf_1' and float(cap) > 0.04 else '_2', master)
            if stronger == master or stronger not in sizes:
                continue
            audit_models(models, (master, stronger))
            scores[(cell, master, stronger)] += float(delay)
            loads[cell] = max(float(cap), loads.get(cell, 0))
    return [dict(kind='size', instance=cell, old=old, new=new, score=score, max_cap_pf=loads[cell])
            for (cell, old, new), score in sorted(scores.items(), key=lambda row: (-row[1], row[0]))]


def screen(source, out, config):
    out.mkdir(parents=True, exist_ok=False)
    netlist = source / 'tt_um_shanebri_top.nl.v'
    odb = source / 'tt_um_shanebri_top.odb'
    spef = source / 'tt_um_shanebri_top.nom.spef'
    sdc = source / 'tt_um_shanebri_top.sdc'
    state = source / 'state_out.json'
    stored = json.loads((source.parent / 'evidence.json').read_text())['variants']['linked']['artifacts']
    for key, file in dict(nl=netlist, odb=odb, spef=spef, sdc=sdc, state=state).items():
        if sha(file) != stored[key]['sha256']:
            raise ValueError(f'Retained artifact differs: {file}')
    slow = REQUIRED_CORNERS[0]
    libs = config['CELL_LIBS']
    model = Path(config['PDK_ROOT']) / 'ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_stdcell.v'
    cells = set.intersection(*(set(re.findall(r'\bcell\s*\(\s*(sg13cmos5l_\w+)', '\n'.join(Path(f).read_text() for f in libs[corner])))
                               for corner in REQUIRED_CORNERS))
    report = source / slow / 'max.rpt'
    recipe = plan(report, model.read_text(), cells)
    if not recipe:
        raise ValueError('No candidate sizing targets discovered')
    write_json(out / 'ranked_sizes.json', recipe)
    write_json(out / 'inputs.json', {str(path): sha(path) for path in (state, odb, netlist, spef, sdc, report, model)})
    for label in ('control', 'focused', 'expanded', 'residual'):
        run = out / label
        run.mkdir()
        tcl = run / 'screen.tcl'
        if label == 'residual':
            selected = recipe[:30]
            previous = {op['instance'] for op in selected}
            additional = plan(out / 'expanded' / (slow + '-max.rpt'), model.read_text(), cells)
            selected += [op for op in additional if op['instance'] not in previous][:16]
        else:
            selected = recipe[:{'control': 0, 'focused': 8, 'expanded': 30}[label]]
        write_json(run / 'sizes.json', selected)
        commands = ['define_corners ' + ' '.join(REQUIRED_CORNERS)]
        for corner in REQUIRED_CORNERS:
            commands.extend(f'read_liberty -corner {corner} {{{lib}}}' for lib in libs[corner])
        commands += [f'read_db {{{odb}}}', f'read_sdc {{{sdc}}}', 'set_propagated_clock [all_clocks]',
                     'set block [ord::get_db_block]', 'set sta_report_default_digits 9']
        for op in selected:
            name, old, new = (op[key] for key in ('instance', 'old', 'new'))
            commands += [f'set cell [$block findInst {{{name}}}]',
                         f'if {{$cell eq "NULL" || [[$cell getMaster] getName] ne "{old}"}} {{error "Unexpected {name}"}}',
                         f'replace_cell {{{name}}} {new}',
                         f'if {{[[$cell getMaster] getName] ne "{new}"}} {{error "Sizing failed for {name}"}}']
        for corner in REQUIRED_CORNERS:
            commands += [f'read_spef -corner {corner} {{{spef}}}',
                         f'report_checks -corner {corner} -path_delay max -sort_by_slack -group_path_count 50 '
                         f'-format full_clock_expanded -fields {{slew cap input net fanout}} > {{{run / (corner + "-max.rpt")}}}',
                         f'report_checks -corner {corner} -path_delay min -sort_by_slack -group_path_count 20 '
                         f'-format full_clock_expanded -fields {{slew cap input net fanout}} > {{{run / (corner + "-min.rpt")}}}',
                         f'report_check_types -corner {corner} -max_slew -max_capacitance -max_fanout -violators > {{{run / (corner + "-electrical.rpt")}}}']
        tcl.write_text('\n'.join(commands) + '\n')
        with (run / 'openroad.log').open('x') as log:
            subprocess.run(['openroad', '-no_init', '-exit', str(tcl)], stdout=log, stderr=subprocess.STDOUT, check=True)
        if re.search(r'^\[ERROR|^Error:', (run / 'openroad.log').read_text(), re.M):
            raise ValueError(f'OpenROAD reported an error in {run}')
        for corner in REQUIRED_CORNERS:
            for delay in ('max', 'min'):
                print(label, corner, delay, min(row['slack'] for row in paths((run / f'{corner}-{delay}.rpt').read_text())), flush=True)


def electrical_repairs(reports, netlist):
    instances = {name: (master, dict(PORT.findall(body))) for master, name, body in INSTANCE.findall(netlist.read_text())}
    targets = set()
    for report in reports:
        for pin in re.findall(r'^\s*(\S+/[XYQ])\s+[^\n]*\(VIOLATED\)', report.read_text(), re.M):
            cell, port = pin.split('/')
            if port not in instances[cell][1]:
                raise ValueError(f'Reported driver absent from exact netlist: {pin}')
            targets.add(pin)
    return [dict(kind='buffer', target=pin, old=instances[pin.split('/')[0]][0], max_loads=4,
                 location='sink_centroid') for pin in sorted(targets)]


def route(source, out, raw, sizes, add_electrical, preserve, tail_from=None, seed_only=False):
    import sys
    from librelane.common import Path as ViewPath
    from librelane.config import Config, Variable
    from librelane.flows.classic import Classic
    from librelane.state import DesignFormat, State
    from librelane.steps import Step
    from librelane.steps.openroad import DetailedPlacement, DetailedRouting
    from data_eco_trial import script
    from finalize_routes import unfixed_nets_def
    from production_flow import FinalizeRoutes, PrepareSignalRoutes, RouteAcceptance, run_tool

    validate_config(raw)
    if raw['MACROS']:
        raise ValueError('Expected the retained macro-free candidate')
    out.mkdir(parents=True, exist_ok=False)
    tool = Path(__file__).resolve().parent
    stored = json.loads((source.parent / 'evidence.json').read_text())['variants']['linked']['artifacts']
    retained = {}
    for key in ('def', 'odb', 'nl', 'sdc', 'spef', 'state'):
        path = source / Path(stored[key]['workspace_copy']).name
        if sha(path) != stored[key]['sha256']:
            raise ValueError(f'Physically retained {key} differs from its receipt')
        retained[key] = path
    reports = [source / 'independent_replay' / (corner + '-baseline') / 'electrical.rpt' for corner in REQUIRED_CORNERS]
    if tail_from:
        prior_path = find_state(tail_from)
        prior = json.loads(prior_path.read_text())
        prior_stamp = json.loads((tail_from.parent / 'strict_result.json').read_text())
        if prior_stamp['state_sha256'] != sha(prior_path) or sha(Path(prior['sdc'])) != sha(retained['sdc']):
            raise ValueError('Tail ECO must be bound to an extracted trial with the unchanged signal SDC')
        retained.update({key: Path(prior[key]) for key in ('def', 'odb', 'nl', 'sdc')},
                        state=prior_path, spef=nominal_view(prior['spef']))
        reports = [prior_path.parent / corner / 'checks.rpt' for corner in REQUIRED_CORNERS]
    state = json.loads(retained['state'].read_text())
    model = Path(raw['PDK_ROOT']) / 'ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_stdcell.v'
    operations = list(sizes)
    if add_electrical:
        electrical = electrical_repairs(reports, retained['nl'])
        replacements = {op['instance']: op['new'] for op in sizes}
        for op in electrical:
            op['old'] = replacements.get(op['target'].split('/')[0], op['old'])
        operations += electrical
    # Keep power, positions and clock signals across the matched run. The
    # native legalizer may move neighbors to make room for the resized cells.
    raw.update(VERILOG_FILES=[], PNR_SDC_FILE=str(retained['sdc']), SIGNOFF_SDC_FILE=str(retained['sdc']),
               RCX_SDC_FILE=str(retained['sdc']), PL_OPTIMIZE_MIRRORING=False, PNR_CORNERS=list(REQUIRED_CORNERS))
    if tail_from:
        # The exact tail input already has zero routed antenna violations.
        # Avoid another estimate-based diode pass. Native post-DRT antenna
        # repair and final antenna acceptance still use the pinned settings.
        if state['metrics']['route__antenna_violation__count'] != 0:
            raise ValueError('Require antenna-clean tail input')
        raw['RUN_ANTENNA_REPAIR'] = False
    prep = out / 'strip_fill.tcl'
    prep.write_text('source $::env(SCRIPTS_DIR)/openroad/common/io.tcl\nread_current_odb\nremove_fillers\nwrite_views\n')
    eco = out / 'eco.tcl'
    recipe_script = script(operations)
    if tail_from:
        suffix = re.sub(r'\W', '_', out.name)
        recipe_script = recipe_script.replace('eco_data_', f'eco_data_{suffix}_').replace('eco_net_', f'eco_net_{suffix}_')
    eco.write_text(recipe_script)
    recipe = out / 'recipe.json'
    write_json(recipe, operations)
    # The historical auditor expects the pre-ECO strength for a buffered
    # driver. Record and validate both stages when a driver is also sized.
    audit_operations = [{**op, 'old': next((size['old'] for size in sizes if size['instance'] == op['target'].split('/')[0]), op['old'])}
                        if op['kind'] == 'buffer' else op for op in operations]
    audit_recipe = out / 'audit_recipe.json'
    write_json(audit_recipe, audit_operations)
    qualification = out / 'qualification_tools'
    qualification.mkdir()
    # Use the existing strict checks with the old fixed sink count replaced
    # by the exact netlist/ODB identity audit performed below.
    accept = (tool / 'qualify_final_route.py').read_text()
    old_clock = "topology['clock_sink_count'] != 2421 or topology['clock_buffer_outputs_above8']"
    if accept.count(old_clock) != 1:
        raise ValueError('Historical clock check changed')
    accept = accept.replace(old_clock, "topology['clock_buffer_outputs_above8']")
    # The route checker resolves its companion scripts next to itself.
    for path in tool.glob('*.py'):
        (qualification / path.name).write_bytes(path.read_bytes())
    (qualification / 'report_io_paths.tcl').write_bytes((tool / 'report_io_paths.tcl').read_bytes())
    route_check = qualification / 'qualify_final_route.py'
    route_check.write_text(accept)

    class StripFill(DetailedPlacement):
        id = 'OpenROAD.StripFill'

        def get_script_path(self):
            return str(prep)

    class DataECO(DetailedPlacement):
        id = 'OpenROAD.EngineLinkECO'

        def get_script_path(self):
            return str(eco)

        def run(self, state_in, **kwargs):
            views, metrics = super().run(state_in, **kwargs)
            run_tool(self, 'audit_data_eco.py', ['--before', state_in[DesignFormat.ODB],
                     '--odb', views[DesignFormat.ODB], '--recipe', audit_recipe, '--pdk-model', model,
                     '--out', Path(self.step_dir) / 'eco_audit.json'])
            return views, metrics

    class PreserveRoutes(Step):
        id = 'PIO.PreserveEngineLinkWires'
        inputs = outputs = [DesignFormat.ODB, DesignFormat.DEF]

        def run(self, state_in, **kwargs):
            dest = Path(self.step_dir) / ('routing_seed' if seed_only else 'preserved')
            run_tool(self, 'preserve_routes.py', ['--before', retained['odb'], '--before-def', retained['def'],
                     '--after', state_in[DesignFormat.ODB], '--after-def', state_in[DesignFormat.DEF], '--out', dest])
            return {DesignFormat.ODB: ViewPath(str(dest / 'preserved.odb')),
                    DesignFormat.DEF: ViewPath(str(dest / 'preserved.def'))}, {}

    class SeedRouting(DetailedRouting):
        def get_script_path(self):
            return str(Path(self.step_dir) / 'seed_route.tcl')

        def run(self, state_in, **kwargs):
            unfixed = Path(self.step_dir) / 'unfixed_seed.def'
            unfixed.write_text(unfixed_nets_def(Path(state_in[DesignFormat.DEF]).read_text()))
            native = Path(DetailedRouting.get_script_path(self)).read_text()
            if native.count('read_current_odb') != 1:
                raise ValueError('Native detailed-routing entrypoint changed')
            Path(self.get_script_path()).write_text(native.replace('read_current_odb',
                'read_current_odb\nread_def -floorplan_initialize {' + str(unfixed) + '}', 1))
            return super().run(state_in, **kwargs)

    class Accept(RouteAcceptance):
        config_vars = RouteAcceptance.config_vars + [Variable('FP_DEF_TEMPLATE', ViewPath, 'Qualified signal-pin and die template')]

        def run(self, state_in, **kwargs):
            run = Path(self.step_dir).parent
            run_tool(self, 'engine_link_trial.py', ['--audit-clock', state_in[DesignFormat.NETLIST],
                     state_in[DesignFormat.ODB], Path(self.step_dir) / 'exact_clock_sinks.json'])
            with (Path(self.step_dir) / 'qualification.log').open('x') as log:
                subprocess.run([sys.executable, str(route_check), '--run', str(run), '--pdk-root',
                                str(self.config['PDK_ROOT']), '--out', str(Path(self.step_dir) / 'qualification')],
                               stdout=log, stderr=subprocess.STDOUT, check=True)
            return {}, {}

    steps = [StripFill, PrepareSignalRoutes, DataECO]
    first = next(i for i, step in enumerate(Classic.Steps) if step.id == 'OpenROAD.GlobalRouting')
    for step in Classic.Steps[first:]:
        if step.id == 'OpenROAD.DetailedRouting' and preserve:
            steps.append(PreserveRoutes)
        steps.append(SeedRouting if step.id == 'OpenROAD.DetailedRouting' and seed_only else step)
        if step.id == 'OpenROAD.DetailedRouting':
            steps.append(FinalizeRoutes)
        if step.id == 'OpenROAD.STAPostPNR':
            steps.append(Accept)

    class RepairFlow(Classic):
        Steps = steps

    variables = RepairFlow.get_all_config_variables(RepairFlow)
    names = {v.name for v in variables}
    config, _ = Config.load({k: v for k, v in raw.items() if k in names}, flow_config_vars=variables,
                            design_dir=str(ROOT / 'src'), pdk_root=raw['PDK_ROOT'], _load_pdk_configs=False)
    pre = {key: str(retained[key]) for key in ('def', 'odb', 'nl', 'sdc')}
    synthesis_keys = ('design__inferred_latch__count', 'design__instance_unmapped__count', 'synthesis__check_error__count')
    pre['metrics'] = {k: state['metrics'][k] for k in synthesis_keys}
    initial = State.loads(json.dumps(pre))
    initial.validate()
    write_json(out / 'inputs.json', dict(source={str(path): sha(path) for path in retained.values()},
               recipe_sha256=sha(recipe), preserve_routes=preserve, routes_used_as_seed_only=seed_only,
               verilog_model_sha256=sha(model)))
    try:
        RepairFlow(config).start(with_initial_state=initial, _force_run_dir=str(out / 'run'))
    finally:
        if list((out / 'run').glob('*-openroad-stapostpnr/state_out.json')):
            state_path = find_state(out / 'run')
            write_json(out / 'strict_result.json', dict(state_sha256=sha(state_path),
                       errors=check_metrics(json.loads(state_path.read_text())['metrics'])))


def finish(run, out, parent_config):
    """Finish qualification of an exact post-route view without rerouting it."""
    import shutil
    import sys
    from librelane.config import Config
    from librelane.flows.classic import Classic
    from librelane.state import State

    state_path = find_state(run)
    state = json.loads(state_path.read_text())
    frozen = json.loads((run.parent / 'strict_result.json').read_text())
    if frozen['state_sha256'] != sha(state_path) or check_metrics(state['metrics']):
        raise ValueError('Require exact passing strict post-route metrics')
    raw = json.loads((run / 'resolved.json').read_text())
    parent = json.loads(parent_config.read_text())
    validate_config(raw)
    raw['FP_DEF_TEMPLATE'] = parent['FP_DEF_TEMPLATE']
    view = out / 'accepted_view'
    view.mkdir(parents=True, exist_ok=False)
    tools = out / 'qualification_tools'
    shutil.copytree(run.parent / 'qualification_tools', tools)
    write_json(view / 'resolved.json', raw)
    for path in (state_path.parent, *run.glob('*-openroad-finalizeroutes')):
        (view / path.name).symlink_to(path, target_is_directory=True)
    accepted = view / '00-pio-routeacceptance'
    accepted.mkdir()
    with (accepted / 'qualification.log').open('x') as log:
        subprocess.run(['openroad', '-no_init', '-exit', '-python', str(tools / 'engine_link_trial.py'),
                        '--audit-clock', state['nl'], state['odb'], str(accepted / 'exact_clock_sinks.json')],
                       stdout=log, stderr=subprocess.STDOUT, check=True)
        subprocess.run([sys.executable, str(tools / 'qualify_final_route.py'), '--run', str(view), '--pdk-root',
                        raw['PDK_ROOT'], '--out', str(accepted / 'qualification')],
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    after_sta = next(i for i, step in enumerate(Classic.Steps) if step.id == 'OpenROAD.STAPostPNR') + 1

    class GDSFlow(Classic):
        Steps = Classic.Steps[after_sta:]

    variables = GDSFlow.get_all_config_variables(GDSFlow)
    names = {v.name for v in variables}
    config, _ = Config.load({k: v for k, v in raw.items() if k in names}, flow_config_vars=variables,
                            design_dir=str(ROOT / 'src'), pdk_root=raw['PDK_ROOT'], _load_pdk_configs=False)
    native = out / 'native_gds'
    GDSFlow(config).start(with_initial_state=State.loads(state_path.read_text()), _force_run_dir=str(native))
    for path in (native / 'final', *native.glob('*-magic-spiceextraction')):
        (view / path.name).symlink_to(path, target_is_directory=True)


def gate_proof(run, out, test_python):
    import os
    import shutil
    import xml.etree.ElementTree as ET

    state_path = find_state(run)
    state = json.loads(state_path.read_text())
    stamp = json.loads((run.parent / 'strict_result.json').read_text())
    if stamp['state_sha256'] != sha(state_path) or check_metrics(state['metrics']):
        raise ValueError('Require the exact passing post-route netlist')
    out.mkdir(parents=True, exist_ok=False)
    ignored = shutil.ignore_patterns('sim_build', '__pycache__', '*.fst', '*.vcd', 'results.xml', 'gate_level_netlist.v')
    for name in ('test', 'src', 'tools', 'examples'):
        shutil.copytree(ROOT / name, out / name, ignore=ignored)
    test = out / 'test'
    netlist = test / 'gate_level_netlist.v'
    shutil.copy2(state['nl'], netlist)
    config = json.loads((run / 'resolved.json').read_text())
    env = dict(os.environ, PDK_ROOT=config['PDK_ROOT'], GATES='yes', COMPILE_ARGS='-DCOCOTB_RUNNER=1',
               PATH=str(test_python.parent) + ':' + os.environ['PATH'], PYTHONDONTWRITEBYTECODE='1')
    version = subprocess.run(['iverilog', '-V'], env=env, capture_output=True, text=True, check=True)
    (out / 'iverilog-version.log').write_text(version.stdout + version.stderr)
    if not re.search(r'Icarus Verilog version 13\.0\b', version.stdout):
        raise ValueError('Gate tests require Icarus 13.0')
    manifest = dict(status='running', state_sha256=sha(state_path), netlist=str(netlist), netlist_sha256=sha(netlist),
                    sources_sha256={str(path.relative_to(out)): sha(path) for path in test.rglob('*') if path.is_file()})
    write_json(out / 'manifest.json', manifest)
    with (out / 'gate_tests.log').open('x') as log:
        subprocess.run(['make', '-B', 'GATES=yes', 'ENGINE_LINK=yes', 'FST='], cwd=test, env=env,
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    results = test / 'results.xml'
    tree = ET.parse(results)
    if len(tree.findall('.//testcase')) != 42 or any(tree.findall('.//' + key) for key in ('failure', 'error', 'skipped')):
        raise ValueError('Require 42 passing functional gate tests')
    manifest.update(status='complete', tests=42, results=str(results), results_sha256=sha(results))
    write_json(out / 'manifest.json', manifest)


def precheck_proof(state_path, out, tooling):
    import os
    import shutil
    import xml.etree.ElementTree as ET

    out.mkdir(parents=True, exist_ok=False)
    state = json.loads(state_path.read_text())
    config = json.loads((state_path.parent.parent / 'resolved.json').read_text())
    if check_metrics(state['metrics']):
        raise ValueError('Require passing route evidence before precheck')
    project = out / 'project'
    project.mkdir()
    shutil.copy2(ROOT / 'info.yaml', project / 'info.yaml')
    files = {kind: project / Path(state[kind]).name for kind in ('gds', 'lef')}
    files['nl'] = files['gds'].with_suffix('.v')
    for kind, destination in files.items():
        shutil.copy2(state[kind], destination)
    shutil.copytree(tooling / 'tt/precheck', out / 'precheck',
                    ignore=shutil.ignore_patterns('reports', '__pycache__', '.pytest_cache'))
    (out / 'precheck/reports').mkdir(exist_ok=True)
    (out / 'tech').symlink_to((tooling / 'tt/tech').resolve(), target_is_directory=True)
    result = dict(status='running', inputs={kind: dict(path=str(path), sha256=sha(path)) for kind, path in files.items()})
    write_json(out / 'manifest.json', result)
    env = dict(os.environ, PDK_ROOT=config['PDK_ROOT'], PDK='ihp-sg13cmos5l', PYTHONPATH='', PYTHONDONTWRITEBYTECODE='1')
    try:
        with (out / 'precheck.log').open('x') as log:
            subprocess.run([str(tooling / 'precheck-venv/bin/python'), str(out / 'precheck/precheck.py'),
                            '--gds', str(files['gds']), '--tech', 'ihp-sg13cmos5l'], cwd=out / 'precheck',
                           env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        report = out / 'precheck/reports/results.xml'
        tree = ET.parse(report)
        cases = tree.findall('.//testcase')
        names = {(case.get('classname'), case.get('name')) for case in cases}
        if len(cases) != 9 or len(names) != 9 or any(tree.findall('.//' + k) for k in ('failure', 'error', 'skipped')):
            raise ValueError('Require nine distinct passing precheck results')
        result.update(status='complete', tests=9, results=str(report), results_sha256=sha(report))
    except Exception as exc:
        result.update(status='failed', error=str(exc))
        raise
    finally:
        write_json(out / 'manifest.json', result)


def qualify(run, out, tooling, test_python):
    import os
    import sys
    import time

    config = json.loads((run / 'resolved.json').read_text())
    script_dir = run.parent / 'qualification_tools'
    source = (script_dir / 'qualify_gds_artifact.py').read_text()
    replacements = {
        "['make','-B','GATES=yes']": "['make','-B','GATES=yes','ENGINE_LINK=yes','FST=']",
        'GATES=\'yes\')': "GATES='yes', COMPILE_ARGS='-DCOCOTB_RUNNER=1')",
        'len(cases)!=39': 'len(cases)!=42',
        '39 gate': '42 gate',
        "if precheck.findall('.//failure') or precheck.findall('.//error') or not precheck.findall('.//testcase'):":
            "precheck_cases = precheck.findall('.//testcase')\n"
            "        names = {(case.get('classname'), case.get('name')) for case in precheck_cases}\n"
            "        if len(precheck_cases) != 9 or len(names) != 9 or any(\n"
            "                precheck.findall('.//' + kind) for kind in ('failure', 'error', 'skipped')):",
    }
    for old, new in replacements.items():
        if old not in source:
            raise ValueError(f'Qualification entrypoint changed: {old}')
        source = source.replace(old, new)
    precheck = run.parent / 'precheck_proof/manifest.json'
    if precheck.is_file():
        for _ in range(540):
            if json.loads(precheck.read_text())['status'] != 'running':
                break
            time.sleep(10)
        if json.loads(precheck.read_text())['status'] != 'complete':
            raise ValueError(f'Parallel precheck did not complete: {precheck}')
        start = source.index("        project = out/'project'; project.mkdir()")
        end = source.index("        test = out/'test'\n", start)
        use_precheck = '''        precheck_path = Path(os.environ['PIO_PRECHECK_PROOF'])
        proof = json.loads(precheck_path.read_text())
        if proof['status'] != 'complete' or proof['tests'] != 9:
            raise ValueError('Parallel precheck is incomplete')
        for kind, path in dict(gds=gds, lef=lef, nl=nl).items():
            artifact = proof['inputs'][kind]
            if sha(path) != artifact['sha256'] or sha(Path(artifact['path'])) != artifact['sha256']:
                raise ValueError('Precheck input differs from the final layout: '+kind)
        report = Path(proof['results'])
        precheck = ET.parse(report)
        cases = precheck.findall('.//testcase')
        names = {(case.get('classname'), case.get('name')) for case in cases}
        if (len(cases) != 9 or len(names) != 9 or sha(report) != proof['results_sha256'] or any(
                precheck.findall('.//' + key) for key in ('failure', 'error', 'skipped'))):
            raise ValueError('Invalid parallel precheck result')
        manifest['checks']['tt_precheck'] = dict(status='pass', tests=9, proof=str(precheck_path),
                                                proof_sha256=sha(precheck_path))
        env = dict(os.environ, PDK_ROOT=str(a.pdk_root.resolve()), PDK='ihp-sg13cmos5l',
                   PYTHONPATH='', PYTHONDONTWRITEBYTECODE='1')
'''
        source = source[:start] + use_precheck + source[end:]
    proof = run.parent / 'gate_proof/manifest.json'
    if proof.is_file() and json.loads(proof.read_text())['status'] == 'complete':
        start = source.index("        test = out/'test'\n")
        end = source.index("        manifest['status'] = 'complete'", start)
        use_proof = '''        proof_path = Path(os.environ['PIO_GATE_PROOF'])
        proof = json.loads(proof_path.read_text())
        if (proof['status'] != 'complete' or proof['tests'] != 42
                or proof['state_sha256'] != sha(state_path)
                or proof['netlist_sha256'] != sha(nl)
                or sha(Path(proof['netlist'])) != sha(nl)):
            raise ValueError('Parallel gate proof differs from the exact final artifacts')
        result = Path(proof['results'])
        results = ET.parse(result)
        cases = results.findall('.//testcase')
        if len(cases) != 42 or sha(result) != proof['results_sha256'] or any(
                results.findall('.//' + key) for key in ('failure', 'error', 'skipped')):
            raise ValueError('Invalid parallel functional gate results')
        manifest['checks']['gate_tests'] = dict(status='pass', tests=len(cases), netlist_sha256=sha(nl),
                                               proof=str(proof_path), proof_sha256=sha(proof_path))
'''
        source = source[:start] + use_proof + source[end:]
    script = script_dir / 'qualify_link_gds.py'
    if not script.exists():
        script.write_text(source)
    elif script.read_text() != source:
        raise ValueError('Staged qualification script differs')
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PIO_GATE_PROOF=str(proof), PIO_PRECHECK_PROOF=str(precheck))
    subprocess.run([sys.executable, str(script), '--run', str(run), '--out', str(out),
                    '--pdk-root', config['PDK_ROOT'], '--support-tools', str(tooling / 'tt'),
                    '--precheck-python', str(tooling / 'precheck-venv/bin/python'), '--test-python', str(test_python),
                    '--test-source', str(ROOT / 'test')], env=env, check=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--config', type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--route', action='store_true')
    mode.add_argument('--finish-from', type=Path, metavar='RUN')
    mode.add_argument('--gates-from', type=Path, metavar='RUN')
    mode.add_argument('--precheck-from', type=Path, metavar='STATE')
    mode.add_argument('--qualify', type=Path, metavar='RUN')
    p.add_argument('--sizes', type=Path)
    p.add_argument('--electrical', action='store_true')
    p.add_argument('--preserve', action='store_true')
    p.add_argument('--seed-only', action='store_true', help='Release the restored routes before native detailed routing')
    p.add_argument('--tail-from', type=Path, metavar='RUN')
    p.add_argument('--tooling', type=Path, default=ROOT / 'test/sim_build/production_tooling')
    p.add_argument('--test-python', type=Path, default=Path('/home/shane/eda/pio-test-venv/bin/python'))
    a = p.parse_args()
    if a.qualify:
        qualify(a.qualify.resolve(), a.out.resolve(), a.tooling.resolve(), a.test_python.absolute())
    elif a.gates_from:
        gate_proof(a.gates_from.resolve(), a.out.resolve(), a.test_python.absolute())
    elif a.precheck_from:
        precheck_proof(a.precheck_from.resolve(), a.out.resolve(), a.tooling.resolve())
    elif a.finish_from:
        if a.config is None:
            p.error('--config must identify the qualified parent configuration')
        finish(a.finish_from.resolve(), a.out.resolve(), a.config.resolve())
    else:
        if a.source is None or a.config is None:
            p.error('--source and --config are required for screening or routing')
        cfg = json.loads(a.config.read_text())
        if a.route:
            sizes = json.loads(a.sizes.read_text()) if a.sizes else []
            route(a.source.resolve(), a.out.resolve(), cfg, sizes, a.electrical, a.preserve or a.seed_only,
                  a.tail_from.resolve() if a.tail_from else None, a.seed_only)
        else:
            screen(a.source.resolve(), a.out.resolve(), cfg)

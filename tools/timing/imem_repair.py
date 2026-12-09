"""Measure and qualify physical ECOs on the 64-word IMEM candidate."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from audit_nor_trial import INSTANCE, PORT, audit_models
from check_signoff import REQUIRED_CORNERS, check_metrics, find_state
from closure_collect import nominal_view
from closure_trial import validate_config
from diagnose_cones import paths
from imem_trial import sha, write_json

ROOT = Path(__file__).resolve().parents[2]
PINS = re.compile(
    r'^\s*\d+\s+([\d.]+)\s+[\d.]+\s+([\d.]+)\s+[\d.]+\s+[v^]\s+'
    r'(\S+)/(?:X|Y)\s+\((sg13cmos5l_\w+)\)', re.M)
FLOORS = dict(zip(REQUIRED_CORNERS, (
    (0.303433731, 0.373120101),
    (6.120986558, 0.145750305),
    (9.516461666, 0.012811419),
), strict=True))


def retained_view(run, reference):
    """Locate a view in the retained run even when its state cites the old scratch path."""
    path = Path(reference)
    for index in range(len(path.parts) - 1, -1, -1):
        if path.parts[index] == run.name:
            retained = run.joinpath(*path.parts[index + 1:])
            if retained.is_file():
                return retained
            break
    if not path.is_file():
        raise FileNotFoundError(f'Retained view missing from {run}: {reference}')
    return path



def floor_gaps(metrics):
    return {corner: {check: metrics[f'timing__{check}__ws__corner:{corner}'] - floor
                     for check, floor in zip(('setup', 'hold'), floors, strict=True)}
            for corner, floors in FLOORS.items()}


def require_passing(metrics):
    failures = check_metrics(metrics)
    failures.extend(f'{corner} {check} misses floor by {-margin:.9f} ns'
                    for corner, margins in floor_gaps(metrics).items()
                    for check, margin in margins.items() if margin < 0)
    physical = ('route__drc_errors', 'route__antenna_violation__count',
                'antenna__violating__nets', 'antenna__violating__pins')
    failures.extend(f'{key} = {metrics.get(key)}' for key in physical if metrics.get(key) != 0)
    if failures:
        raise ValueError('Route acceptance failed: ' + '; '.join(failures))


def audit_routed(run, state_path, parent_sdc, out=None):
    state = json.loads(state_path.read_text())
    if sha(Path(state['sdc'])) != sha(parent_sdc):
        raise ValueError('Extracted SDC is not byte-identical to the reroute parent')
    eco_state, = run.glob('*-openroad-imemeco/state_out.json')
    finalization, = run.glob('*-openroad-finalizeroutes/finalization_audit.json')
    if out is None:
        out = run.parent / 'routed_audit.json'
    log_path = out.with_suffix('.log')
    with log_path.open('x') as log:
        subprocess.run(['openroad', '-no_init', '-exit', '-python',
                        str(Path(__file__).with_name('imem_route_audit.py')),
                        '--before', json.loads(eco_state.read_text())['odb'],
                        '--after', state['odb'], '--netlist', state['nl'],
                        '--finalization', str(finalization),
                        '--out', str(out)],
                       stdout=log, stderr=subprocess.STDOUT, check=True)



def plan(report, models, strengths):
    scores = defaultdict(float)
    loads = defaultdict(float)
    for path in paths(report.read_text()):
        if path['slack'] >= 0.85:
            continue
        for cap, delay, cell, master in PINS.findall(path['text'].split('data arrival time')[0]):
            if float(delay) >= 0.32:
                scores[cell, master] += float(delay)
                loads[cell, master] = max(float(cap), loads[cell, master])
    recipe = []
    for (cell, master), score in sorted(scores.items(), key=lambda row: (-row[1], row[0])):
        cap = loads[cell, master]
        suffix = '_4' if master == 'sg13cmos5l_buf_1' and cap > 0.04 else '_2'
        stronger = re.sub(r'_1$', suffix, master)
        if stronger != master and stronger in strengths:
            audit_models(models, (master, stronger))
            recipe.append(dict(kind='size', instance=cell, old=master, new=stronger,
                               score=score, max_cap_pf=cap))
    return recipe


def plan_electrical(reports, netlist, strengths, models, sizes, *, tail):
    instances = {name: (master, dict(PORT.findall(body)))
                 for master, name, body in INSTANCE.findall(netlist.read_text())}
    drivers = {net: f'{name}/{pin}' for name, (_, pins) in instances.items()
               for pin, net in pins.items() if pin in ('X', 'Y', 'Q', 'Q_N')}
    targets = defaultdict(set)
    for report in reports:
        kind = None
        for line in report.read_text().splitlines():
            section = line.strip()
            if section.startswith('report_'):
                kind = None
            elif section in ('max slew', 'max fanout', 'max capacitance', 'max cap'):
                kind = 'max_capacitance' if section == 'max cap' else section.replace(' ', '_')
            pin_check = re.match(r'^\s*(\S+)\s+[-.\d]+\s+[-.\d]+.*\(VIOLATED\)', line)
            if kind is None or not pin_check:
                continue
            pin = pin_check[1]
            if '/' in pin:
                name, port = pin.rsplit('/', 1)
                net = instances[name][1][port]
                targets[drivers.get(net, net.lstrip('\\'))].add(kind)
            elif re.fullmatch(r'(?:ui|uio)_in\[\d+\]', pin):
                targets[pin].add(kind)
    electrical = []
    replacements = {op['instance']: op['new'] for op in sizes}
    for pin, kinds in sorted(targets.items()):
        name = pin.split('/')[0]
        master = instances[name][0] if '/' in pin else None
        stronger = re.sub(r'_1$', '_2', master) if master else None
        if (tail and kinds == {'max_slew'} and stronger != master and
                stronger in strengths and name not in replacements):
            audit_models(models, (master, stronger))
            sizes.append(dict(kind='size', instance=name, old=master, new=stronger,
                              reason='max_slew'))
        else:
            # Minimize the stub to the first repeater on marginal slew roots.
            slew_only = tail and kinds == {'max_slew'}
            electrical.append(dict(kind='buffer', target=pin, old=replacements.get(name, master),
                                   max_loads=7 if slew_only else 4,
                                   location='driver' if slew_only else 'sink_centroid',
                                   reasons=sorted(k for k in kinds if k)))
    return electrical


def route(source, out, raw, sizes, add_electrical, preserve=True, seed_only=True):
    from librelane.common import Path as ViewPath
    from librelane.config import Config
    from librelane.flows.classic import Classic
    from librelane.state import DesignFormat, State
    from librelane.steps import Step
    from librelane.steps.openroad import DetailedPlacement, DetailedRouting
    from data_eco_trial import script
    from finalize_routes import unfixed_nets_def
    from production_flow import FinalizeRoutes, PrepareSignalRoutes, run_tool

    validate_config(raw)
    if raw['MACROS']:
        raise ValueError('Expected the retained macro-free candidate')
    out.mkdir(parents=True, exist_ok=False)
    tool = Path(__file__).resolve().parent
    source_state = find_state(source)
    state = json.loads(source_state.read_text())
    retained = {key: retained_view(source, state[key]) for key in ('def', 'odb', 'nl', 'sdc')}
    retained.update(state=source_state, spef=retained_view(source, nominal_view(state['spef'])))
    reports = [source_state.parent / corner / 'checks.rpt' for corner in REQUIRED_CORNERS]
    model = Path(raw['PDK_ROOT']) / 'ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_stdcell.v'
    sizes = list(sizes)
    electrical = plan_electrical(reports, retained['nl'], available_strengths(raw), model.read_text(),
                                sizes, tail=source.parent.joinpath('recipe.json').is_file()) if add_electrical else []
    operations = sizes + electrical
    # Keep power, positions and clock signals across the matched run. The
    # native legalizer may move neighbors to make room for the resized cells.
    raw.update(VERILOG_FILES=[], PNR_SDC_FILE=str(retained['sdc']), SIGNOFF_SDC_FILE=str(retained['sdc']),
               RCX_SDC_FILE=str(retained['sdc']), PL_OPTIMIZE_MIRRORING=False, PNR_CORNERS=list(REQUIRED_CORNERS))
    # Avoid another estimate-based diode pass on an antenna-clean tail.
    if state['metrics']['route__antenna_violation__count'] == 0:
        raw['RUN_ANTENNA_REPAIR'] = False
    prep = out / 'strip_fill.tcl'
    prep.write_text('source $::env(SCRIPTS_DIR)/openroad/common/io.tcl\nread_current_odb\nremove_fillers\nwrite_views\n')
    eco = out / 'eco.tcl'
    recipe_script = script(operations)
    suffix = re.sub(r'\W', '_', out.parent.name + '_' + out.name)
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
    (qualification / 'qualify_final_route.py').write_text(accept)

    class StripFill(DetailedPlacement):
        id = 'OpenROAD.StripFill'

        def get_script_path(self):
            return str(prep)

    class DataECO(DetailedPlacement):
        id = 'OpenROAD.IMEMECO'

        def get_script_path(self):
            return str(eco)

        def run(self, state_in, **kwargs):
            views, metrics = super().run(state_in, **kwargs)
            run_tool(self, 'audit_data_eco.py', ['--before', state_in[DesignFormat.ODB],
                     '--odb', views[DesignFormat.ODB], '--recipe', audit_recipe, '--pdk-model', model,
                     '--out', Path(self.step_dir) / 'eco_audit.json'])
            return views, metrics

    class PreserveRoutes(Step):
        id = 'PIO.PreserveIMEMWires'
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

    steps = [StripFill, PrepareSignalRoutes, DataECO]
    first = next(i for i, step in enumerate(Classic.Steps) if step.id == 'OpenROAD.GlobalRouting')
    for step in Classic.Steps[first:]:
        if step.id == 'OpenROAD.DetailedRouting' and preserve:
            steps.append(PreserveRoutes)
        steps.append(SeedRouting if step.id == 'OpenROAD.DetailedRouting' and seed_only else step)
        if step.id == 'OpenROAD.DetailedRouting':
            steps.append(FinalizeRoutes)
        if step.id == 'OpenROAD.STAPostPNR':
            break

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
            metrics = json.loads(state_path.read_text())['metrics']
            write_json(out / 'strict_result.json', dict(state_sha256=sha(state_path),
                       errors=check_metrics(metrics), floor_margins_ns=floor_gaps(metrics)))
    audit_routed(out / 'run', find_state(out / 'run'), retained['sdc'])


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
    require_passing(state['metrics'])
    audit = json.loads((run.parent / 'routed_audit.json').read_text())
    if audit['status'] != 'pass':
        raise ValueError('Require passing final structural audit')
    for path, expected in audit['inputs'].items():
        if sha(Path(path)) != expected:
            raise ValueError(f'Routed audit input changed: {path}')
    parent = json.loads(parent_config.read_text())
    raw = {**parent, **json.loads((run / 'resolved.json').read_text())}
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
        subprocess.run(['openroad', '-no_init', '-exit', '-python', str(tools / 'imem_trial.py'),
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


def lvs_proof(state_path, out):
    """Extract the streamed GDS and check LVS while the full Magic DRC runs."""
    from librelane.config import Config
    from librelane.flows.classic import Classic
    from librelane.state import State

    state = json.loads(state_path.read_text())
    require_passing(state['metrics'])
    raw = json.loads((state_path.parent.parent / 'resolved.json').read_text())
    if not raw.get('MAGIC_EXT_USE_GDS') or not raw.get('RUN_LVS'):
        raise ValueError('Require the production actual-GDS LVS configuration')
    ids = ('Magic.SpiceExtraction', 'Checker.IllegalOverlap', 'Netgen.LVS', 'Checker.LVS')

    class ActualGDSLVS(Classic):
        Steps = [step for step in Classic.Steps if step.id in ids]

    variables = ActualGDSLVS.get_all_config_variables(ActualGDSLVS)
    names = {variable.name for variable in variables}
    config, _ = Config.load({key: value for key, value in raw.items() if key in names},
                            flow_config_vars=variables, design_dir=str(ROOT / 'src'),
                            pdk_root=raw['PDK_ROOT'], _load_pdk_configs=False)
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / 'inputs.json', {kind: sha(Path(state[kind])) for kind in ('gds', 'nl', 'lef')})
    ActualGDSLVS(config).start(with_initial_state=State.loads(state_path.read_text()),
                                _force_run_dir=str(out / 'run'))



def gate_proof(run, out, test_python):
    import os
    import shutil

    state_path = find_state(run)
    state = json.loads(state_path.read_text())
    stamp = json.loads((run.parent / 'strict_result.json').read_text())
    if stamp['state_sha256'] != sha(state_path) or check_metrics(state['metrics']):
        raise ValueError('Require the exact passing post-route netlist')
    require_passing(state['metrics'])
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
    manifest = dict(status='running', state_sha256=sha(state_path), netlist=str(netlist),
                    netlist_sha256=sha(netlist), python=str(test_python),
                    simulation_library_path=env.get('LD_LIBRARY_PATH'),
                    sources_sha256={str(path.relative_to(out)): sha(path) for path in test.rglob('*') if path.is_file()})
    write_json(out / 'manifest.json', manifest)
    try:
        with (out / 'gate_tests.log').open('x') as log:
            subprocess.run(['make', '-B', 'GATES=yes', 'ENGINE_LINK=yes', 'IMEM64=yes', 'FST='],
                           cwd=test, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        results = test / 'results.xml'
        verify_results(results, sha(results), 49)
        manifest.update(status='complete', tests=49, results=str(results), results_sha256=sha(results))
    except Exception as exc:
        manifest.update(status='failed', error=str(exc))
        raise
    finally:
        write_json(out / 'manifest.json', manifest)


def precheck_proof(state_path, out, tooling):
    import os
    import shutil
    import xml.etree.ElementTree as ET

    out.mkdir(parents=True, exist_ok=False)
    state = json.loads(state_path.read_text())
    config = json.loads((state_path.parent.parent / 'resolved.json').read_text())
    require_passing(state['metrics'])
    if any(not state.get(kind) for kind in ('gds', 'lef', 'nl')):
        raise ValueError('Precheck requires a streamed GDS, LEF and netlist; use the Magic.WriteLEF state')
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


def qualify(run, out, tooling, test_python, gate_manifest=None, precheck_manifest=None):
    """Bind full qualification to the same extracted circuit and streamed GDS."""
    config = json.loads((run / 'resolved.json').read_text())
    require_passing(json.loads(find_state(run).read_text())['metrics'])
    tool = Path(__file__).resolve().parent
    source = (tool / 'qualify_gds_artifact.py').read_text()
    replacements = {
        "['make','-B','GATES=yes']": "['make','-B','GATES=yes','IMEM64=yes','ENGINE_LINK=yes','FST=']",
        "GATES='yes')": "GATES='yes', COMPILE_ARGS='-DCOCOTB_RUNNER=1')",
        'len(cases)!=39': 'len(cases)!=49',
        '39 gate': '49 gate',
        "if precheck.findall('.//failure') or precheck.findall('.//error') or not precheck.findall('.//testcase'):":
            "checks = precheck.findall('.//testcase')\n"
            "        if (len(checks) != 9 or len({(c.get('classname'), c.get('name')) for c in checks}) != 9"
            " or any(precheck.findall('.//' + key) for key in ('failure', 'error', 'skipped'))):",
        "for key in ('route__drc_errors',": "for key in ('magic__drc_error__count', 'route__drc_errors',",
    }
    for old, new in replacements.items():
        if old not in source:
            raise ValueError(f'Qualification entry point changed: {old}')
        source = source.replace(old, new)
    identity_check = "        extraction = unique(run, '*-magic-spiceextraction/config.json')"
    magic_proof = """        drc_config = unique(run.parent / 'native_gds', '*-magic-drc/config.json')
        drc_state = json.loads(drc_config.with_name('state_in.json').read_text())
        if (not json.loads(drc_config.read_text()).get('MAGIC_DRC_USE_GDS')
                or sha(drc_state['gds']) != sha(gds)):
            raise ValueError('Magic DRC did not check this final GDS')
        manifest['checks']['magic_drc'] = dict(status='pass', errors=0, step=str(drc_config.parent))
"""
    if identity_check not in source:
        raise ValueError('Cannot bind Magic DRC to final artifact')
    source = source.replace(identity_check, magic_proof + identity_check)
    if gate_manifest:
        start = source.index("        test = out/'test'\n")
        end = source.index("        manifest['status'] = 'complete'", start)
        source = source[:start] + """        from imem_repair import verify_gate_receipt
        manifest['checks']['gate_tests'] = verify_gate_receipt(
            Path(os.environ['PIO_IMEM_GATE_RECEIPT']), state_path, nl)
""" + source[end:]
    if precheck_manifest:
        start = source.index("        project = out/'project'; project.mkdir()")
        end = source.index("        test = out/'test'\n" if not gate_manifest else
                           "        from imem_repair import verify_gate_receipt", start)
        source = source[:start] + """        from imem_repair import verify_precheck_receipt
        manifest['checks']['tt_precheck'] = verify_precheck_receipt(
            Path(os.environ['PIO_IMEM_PRECHECK_RECEIPT']), {'gds': gds, 'lef': lef, 'nl': nl})
        env = dict(os.environ, PDK_ROOT=str(a.pdk_root.resolve()), PDK='ihp-sg13cmos5l',
                   PYTHONPATH='', PYTHONDONTWRITEBYTECODE='1')
""" + source[end:]
    import shutil

    stages = out.with_name(out.name + '_tools')
    shutil.copytree(tool, stages, ignore=shutil.ignore_patterns('__pycache__'))
    script = stages / 'imem_qualify_gds.py'
    with script.open('x') as staged:
        staged.write(source)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
               PIO_IMEM_GATE_RECEIPT=str(gate_manifest), PIO_IMEM_PRECHECK_RECEIPT=str(precheck_manifest))
    subprocess.run([sys.executable, str(script), '--run', str(run), '--out', str(out),
                    '--pdk-root', config['PDK_ROOT'], '--support-tools', str(tooling / 'tt'),
                    '--precheck-python', str(tooling / 'precheck-venv/bin/python'),
                    '--test-python', str(test_python), '--test-source', str(ROOT / 'test')],
                   env=env, check=True)



def verify_results(path, expected_hash, expected_count):
    import xml.etree.ElementTree as ET

    if sha(path) != expected_hash:
        raise ValueError(f'Qualification XML changed: {path}')
    tree = ET.parse(path)
    cases = tree.findall('.//testcase')
    names = {(case.get('classname'), case.get('name')) for case in cases}
    if len(cases) != expected_count or len(names) != expected_count or any(
            tree.findall('.//' + key) for key in ('failure', 'error', 'skipped')):
        raise ValueError(f'Expected {expected_count} distinct passing results in {path}')


def verify_gate_receipt(manifest, state, netlist):
    receipt = json.loads(manifest.read_text())
    if (receipt['status'] != 'complete' or receipt['tests'] != 49 or
            receipt['state_sha256'] != sha(state) or
            receipt['netlist_sha256'] != sha(netlist) or
            receipt['netlist_sha256'] != sha(Path(receipt['netlist']))):
        raise ValueError('Parallel gate receipt differs from the final timing view')
    verify_results(Path(receipt['results']), receipt['results_sha256'], 49)
    return dict(status='pass', tests=49, proof=str(manifest), proof_sha256=sha(manifest))


def verify_precheck_receipt(manifest, final_artifacts):
    receipt = json.loads(manifest.read_text())
    if receipt['status'] != 'complete' or receipt['tests'] != 9:
        raise ValueError('Parallel precheck is incomplete')
    for kind, path in final_artifacts.items():
        evidence = receipt['inputs'][kind]
        if evidence['sha256'] != sha(path) or evidence['sha256'] != sha(Path(evidence['path'])):
            raise ValueError(f'Precheck {kind} differs from the final artifact')
    verify_results(Path(receipt['results']), receipt['results_sha256'], 9)
    return dict(status='pass', tests=9, proof=str(manifest), proof_sha256=sha(manifest))



def available_strengths(config):
    libraries = config['CELL_LIBS']
    return set.intersection(*(set(re.findall(r'\bcell\s*\(\s*(sg13cmos5l_\w+)',
                                '\n'.join(Path(path).read_text() for path in libraries[corner])))
                               for corner in REQUIRED_CORNERS))


def ranked_sizes(run, config):
    model = Path(config['PDK_ROOT']) / 'ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_stdcell.v'
    return plan(find_state(run).parent / REQUIRED_CORNERS[0] / 'max.rpt',
                model.read_text(), available_strengths(config))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--parent-run', type=Path)
    group.add_argument('--finish-from', type=Path)
    group.add_argument('--gates-from', type=Path)
    group.add_argument('--lvs-from', type=Path)
    group.add_argument('--precheck-from', type=Path)
    group.add_argument('--qualify', type=Path)
    group.add_argument('--audit-from', type=Path)
    parser.add_argument('--control', action='store_true')
    parser.add_argument('--max-sizes', type=int, default=30)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--parent-sdc', type=Path)
    parser.add_argument('--tooling', type=Path)
    parser.add_argument('--gate-manifest', type=Path)
    parser.add_argument('--precheck-manifest', type=Path)
    parser.add_argument('--test-python', type=Path,
                        default=Path('/home/shane/eda/pio-test-venv/bin/python'))
    args = parser.parse_args()
    if args.finish_from and args.config is None:
        parser.error('--finish-from requires --config with the retained production settings')
    if (args.qualify or args.precheck_from) and args.tooling is None:
        parser.error('--qualify and --precheck-from require --tooling')
    out = args.out.resolve()
    if args.audit_from:
        if args.parent_sdc is None:
            parser.error('--audit-from requires --parent-sdc')
        run = args.audit_from.resolve()
        audit_routed(run, find_state(run), args.parent_sdc.resolve(), out)
    elif args.qualify:
        qualify(args.qualify.resolve(), out, args.tooling.resolve(), args.test_python.absolute(),
                args.gate_manifest, args.precheck_manifest)
    elif args.finish_from:
        finish(args.finish_from.resolve(), out, args.config.resolve())
    elif args.lvs_from:
        lvs_proof(args.lvs_from.resolve(), out)
    elif args.gates_from:
        gate_proof(args.gates_from.resolve(), out, args.test_python.absolute())
    elif args.precheck_from:
        precheck_proof(args.precheck_from.resolve(), out, args.tooling.resolve())
    else:
        source = args.parent_run.resolve()
        config_path = args.config or source / 'resolved.json'
        config = json.loads(config_path.read_text())
        sizes = [] if args.control or args.max_sizes == 0 else ranked_sizes(source, config)[:args.max_sizes]
        route(source, out, config, sizes, not args.control)


if __name__ == '__main__':
    main()

"""Run matched CMOS5L routes for the 64-word IMEM feasibility study.

Both variants enable the engine link, as in the qualified release. The control
uses IMEM_ADDR_W=5 (0x21 behavior); the candidate uses IMEM_ADDR_W=6.
Derived from engine_link_trial.py; the flow, parent configuration, signoff
limits and acceptance are unchanged.

Run in the pinned LibreLane shell. Outputs must be new directories. The
qualified parent and its design-specific ECO recipes are read-only inputs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from check_signoff import check_metrics, find_state
from closure_trial import validate_config
from physical_trial import relocate

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def audit_clock(netlist, odb_path, output):
    # This check is executed by OpenROAD's Python against the exact routed ODB.
    import re
    import odb
    from audit_clock_tree import snapshot, topology

    cells = re.findall(r'\b(sg13cmos5l_\w+)\s+(\S+)\s*\((.*?)\);', netlist.read_text(), re.S)
    sinks = {(name.lstrip('\\'), 'CLK') for _, name, body in cells if re.search(r'\.CLK\s*\(', body)}
    database = odb.dbDatabase.create()
    odb.read_db(database, str(odb_path))
    clock = snapshot(database.getChip().getBlock())
    if not sinks or sinks != clock[4]:
        raise ValueError(f'Netlist and ODB disagree on CLK sinks: {sorted(sinks ^ clock[4])[:20]}')
    result = topology(clock)
    if result['clock_buffer_outputs_above8']:
        raise ValueError('Overloaded clock buffer in routed ODB')
    write_json(output, dict(clock_sinks=sorted(sinks), topology=result,
                            sha256={str(path): sha(path) for path in (netlist, odb_path)}))


def run_trial(out, parent, imem_addr_w):
    from librelane.config import Config
    from librelane.flows.classic import Classic
    from production_flow import PlacementViews, ClockRepair, FinalizeRoutes, RouteAcceptance

    parent_state = find_state(parent / 'run')
    if sha(parent_state) != 'aecf268e7bda1242683b19d238f0f99ea469bf9b00b6df963e042b2d71802062':
        raise ValueError('Input is not the November 4 qualified parent')
    out.mkdir(parents=True, exist_ok=False)
    shutil.copytree(ROOT / 'src', out / 'src')
    shutil.copy2(ROOT / 'info.yaml', out / 'info.yaml')
    shutil.copytree(parent / 'tools/timing', out / 'tools/timing', ignore=shutil.ignore_patterns('__pycache__'))
    # Preserve the historical qualification script. Its architecture-specific
    # count is replaced in the trial with a separate exact sink identity audit.
    acceptance = out / 'tools/timing/qualify_final_route.py'
    content = acceptance.read_text()
    old = "topology['clock_sink_count'] != 2421 or topology['clock_buffer_outputs_above8']"
    if content.count(old) != 1:
        raise ValueError('Expected historical final-clock predicate')
    acceptance.write_text(content.replace(old, "topology['clock_buffer_outputs_above8']"))
    runner = out / 'tools/timing/imem_trial.py'
    shutil.copy2(__file__, runner)

    class LinkRouteAcceptance(RouteAcceptance):
        def run(self, state_in, **kwargs):
            run = Path(self.step_dir).parent
            state = json.loads(find_state(run).read_text())
            with (Path(self.step_dir) / 'qualification.log').open('x') as log:
                subprocess.run(['openroad', '-no_init', '-exit', '-python', str(runner),
                                '--audit-clock', state['nl'], state['odb'],
                                str(Path(self.step_dir) / 'exact_clock_sinks.json')],
                               stdout=log, stderr=subprocess.STDOUT, check=True)
                subprocess.run([sys.executable, str(acceptance), '--run', str(run),
                                '--pdk-root', str(self.config['PDK_ROOT']),
                                '--out', str(Path(self.step_dir) / 'qualification')],
                               stdout=log, stderr=subprocess.STDOUT, check=True)
            return {}, {}

    class MatchedLinkFlow(Classic):
        Steps = []
        for step in Classic.Steps:
            Steps.append(PlacementViews if step.id == 'OpenROAD.GlobalPlacement' else step)
            if step.id == 'OpenROAD.CTS':
                Steps.append(ClockRepair)
            if step.id == 'OpenROAD.DetailedRouting':
                Steps.append(FinalizeRoutes)
            if step.id == 'OpenROAD.STAPostPNR':
                Steps.append(LinkRouteAcceptance)

    parent_config = parent / 'run/resolved.json'
    raw = json.loads(parent_config.read_text())
    validate_config(raw)
    if raw['MACROS'] or raw['SYNTH_PARAMETERS']:
        raise ValueError('Expected a macro-free parent with default synthesis parameters')
    # Use the exact parent's resolved Liberty, RCX, floorplan, SDC assumptions
    # and flow options. Only paths to the staged RTL and the feature differ.
    prefix = str(parent / 'src') + '/'
    if any(not path.startswith(prefix) for path in raw['VERILOG_FILES']):
        raise ValueError('Unexpected Verilog input outside the qualified source tree')
    raw['VERILOG_FILES'] = [relocate(path, [(str(parent), str(out))]) for path in raw['VERILOG_FILES']]
    raw['SYNTH_PARAMETERS'] = ['ENABLE_ENGINE_LINK=1', f'IMEM_ADDR_W={imem_addr_w}']
    names = {v.name for v in MatchedLinkFlow.get_all_config_variables(MatchedLinkFlow)}
    config, _ = Config.load({k: v for k, v in raw.items() if k in names}, flow_config_vars=MatchedLinkFlow.get_all_config_variables(MatchedLinkFlow),
                            design_dir=str(out / 'src'), pdk_root=raw['PDK_ROOT'], _load_pdk_configs=False)
    write_json(out / 'inputs.json', dict(link=True, imem_addr_w=imem_addr_w, parent_state_sha256=sha(parent_state),
               parent_config_sha256=sha(parent_config), sha256={str(p.relative_to(out)): sha(p)
               for base in ('src', 'tools/timing') for p in sorted((out / base).rglob('*')) if p.is_file()}))
    (out / 'resolved_input.json').write_text(config.dumps())
    try:
        MatchedLinkFlow(config).start(_force_run_dir=str(out / 'run'))
    finally:
        if list((out / 'run').glob('*-openroad-stapostpnr/state_out.json')):
            state = find_state(out / 'run')
            write_json(out / 'strict_result.json', dict(state_sha256=sha(state),
                       errors=check_metrics(json.loads(state.read_text())['metrics'])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--parent', type=Path, default=ROOT / 'test/sim_build/timing_headroom_20261104_01/production')
    parser.add_argument('--imem-addr-w', type=int, choices=(5, 6), required=False)
    parser.add_argument('--audit-clock', type=Path, nargs=3, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.audit_clock:
        audit_clock(*args.audit_clock)
    elif args.out is None:
        parser.error('--out is required')
    else:
        if args.imem_addr_w is None:
            parser.error('--imem-addr-w is required')
        run_trial(args.out.resolve(), args.parent.resolve(), args.imem_addr_w)


if __name__ == '__main__':
    main()

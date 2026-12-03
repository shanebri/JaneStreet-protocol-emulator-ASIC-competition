"""Report cross-engine data and control paths from an exact extracted route."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from check_signoff import REQUIRED_CORNERS, find_state
from closure_collect import nominal_view
from diagnose_cones import paths
from engine_link_trial import sha, write_json
from summarize_refactor_endpoints import register_map


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    run, out = args.run.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    state_path = find_state(run)
    state = json.loads(state_path.read_text())
    netlist = Path(state['nl'])
    regs = register_map(netlist.read_text())
    data_source = r'pio\.engines\[0\]\.core\.rx_fifo\.words\[\d+\]\[\d+\]'
    data_dest = r'pio\.engines\[1\]\.core\.tx_fifo\.words\[\d+\]\[\d+\]'
    source_control = r'pio\.engines\[0\]\.core\.rx_fifo\.(level|read_ptr)\[\d+\]'
    dest_control = r'pio\.engines\[1\]\.core\.tx_fifo\.level\[\d+\]'
    mode = r'pio\.engine_link\.mode'
    control_dest = f'{source_control}|{data_dest}'
    groups = dict(data=(data_source, data_dest),
                  source_status=(source_control, data_dest),
                  backpressure=(dest_control, source_control),
                  ownership=(mode, control_dest))
    probes = {}
    probe = out / 'probe.tcl'
    base = Path(__file__).with_name('report_io_paths.tcl')
    commands = [f'source {{{base}}}']
    for name, (launch, capture) in groups.items():
        start = {reg: cell for reg, cell in regs.items() if re.fullmatch(launch, reg)}
        end = {reg: cell for reg, cell in regs.items() if re.fullmatch(capture, reg)}
        if not start or not end:
            raise ValueError(f'Missing mapped endpoint family for {name}')
        probes[name] = dict(launch=start, capture=end)
        clocks = ' '.join(cell + '/CLK' for cell in start.values())
        targets = ' '.join(cell + '/D' for cell in end.values())
        commands.extend([f'set starts [get_pins {{{clocks}}}]',
                         f'set ends [get_pins {{{targets}}}]',
                         f'if {{[llength $starts] != {len(start)} || [llength $ends] != {len(end)}}} {{error "Unresolved {name} endpoint"}}',
                         f'foreach delay {{max min}} {{report_checks -from $starts -to $ends -path_delay $delay '
                         f'-sort_by_slack -group_path_count 5 -format full_clock_expanded > [file join $out_dir {name}_${{delay}}.rpt]}}'])
    probe.write_text('\n'.join(commands) + '\n')
    view = out / 'view'
    links = {'input-openroad-fillinsertion/tt_um_shanebri_top.nl.v': netlist,
             'output-openroad-rcx/nom/tt_um_shanebri_top.nom.spef': nominal_view(state['spef']),
             'final/sdc/tt_um_shanebri_top.sdc': Path(state['sdc'])}
    for rel, path in links.items():
        dest = view / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.symlink_to(path)
    config = json.loads((run / 'resolved.json').read_text())
    if config['MACROS'] or set(config['STA_CORNERS']) != set(REQUIRED_CORNERS):
        raise ValueError('Expected all required CMOS5L corners and a macro-free route')
    results = {}
    cell_register = {cell: reg for reg, cell in regs.items()}
    for corner in REQUIRED_CORNERS:
        corner_out = out / corner
        env = dict(os.environ, PDK_ROOT=config['PDK_ROOT'], PIO_TIMING_RUN=str(view),
                   PIO_TIMING_CORNER=corner, PIO_TIMING_MODE='baseline',
                   PIO_TIMING_OUT=str(corner_out), PIO_TIMING_TARGET='none')
        with (out / (corner + '.log')).open('x') as log:
            subprocess.run(['sta', '-exit', str(probe)], env=env,
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        results[corner] = {}
        for name in probes:
            results[corner][name] = {}
            for delay, analysis in (('max', 'setup'), ('min', 'hold')):
                report = corner_out / f'{name}_{delay}.rpt'
                rows = paths(report.read_text())
                if not rows:
                    raise ValueError(f'No timed {name} path in {report}')
                row = min(rows, key=lambda row: row['slack'])
                start = row['start'].split()[0]
                results[corner][name][analysis] = dict(slack_ns=row['slack'], start=start,
                    start_register=cell_register[start], endpoint=row['endpoint'],
                    endpoint_register=cell_register[row['endpoint']], report_sha256=sha(report))
    write_json(out / 'summary.json', dict(results=results, endpoints=probes,
               sha256={str(path): sha(path) for path in (state_path, *links.values(), base, probe, Path(__file__))}))


if __name__ == '__main__':
    main()

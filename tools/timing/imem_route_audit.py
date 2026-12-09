"""Compare the declared post-ECO circuit with the extracted route."""
import argparse
import json
from pathlib import Path

from audit_clock_tree import snapshot, topology
from audit_nor_trial import INSTANCE, PORT
from imem_trial import sha, write_json


def read_snapshot(path):
    import odb

    database = odb.dbDatabase.create()
    odb.read_db(database, str(path))
    return snapshot(database.getChip().getBlock())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('before', 'after', 'finalization', 'netlist', 'out'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    before = read_snapshot(args.before)
    after = read_snapshot(args.after)
    old, new = before[0], after[0]
    if before[1:3] != after[1:3] or topology(before) != topology(after):
        raise ValueError('Reroute changed signal nets, port connections or clock topology')
    for name, cell in old.items():
        if cell[1] and new.get(name) != cell:
            raise ValueError(f'Reroute changed post-ECO cell or connection {name}')
    netlist = {name: (master, dict(PORT.findall(body)))
               for master, name, body in INSTANCE.findall(args.netlist.read_text())}
    diodes = {}
    for name in new.keys() - old.keys():
        master, pins = new[name]
        if not pins and master.startswith(('sg13cmos5l_fill', 'sg13cmos5l_decap')):
            continue
        if master != 'sg13cmos5l_antennanp' or set(pins) != {'A'} or pins['A'] not in before[2]:
            raise ValueError(f'Unexpected cell added by routing: {name}: {new[name]}')
        signal = pins['A'].replace(r'\[', '[').replace(r'\]', ']')
        if (name not in netlist or netlist[name][0] != master or
                netlist[name][1].get('A', '').strip().lstrip('\\') != signal):
            raise ValueError(f'Added diode absent or misconnected in exported netlist: {name}')
        diodes[name] = pins['A']
    finalization = json.loads(args.finalization.read_text())
    final_diodes = finalization['added_antenna_diodes']
    if finalization['status'] != 'pass' or any(diodes.get(name) != net for name, net in final_diodes.items()):
        raise ValueError('Final DRT diode audit is inconsistent with routed netlist')
    write_json(args.out, dict(status='pass', clock_unchanged=True, routing_diodes=diodes,
                             final_drt_diodes=final_diodes,
                             inputs={str(path): sha(path) for path in
                                     (args.before, args.after, args.finalization, args.netlist)}))


if __name__ == '__main__':
    main()

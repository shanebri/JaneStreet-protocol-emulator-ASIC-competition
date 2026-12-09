"""Package the qualified repair_06 views from their preserved run directories."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from verify_imem64_release import (
    BINDINGS, PARAMETERS, PARENT, RELEASE, REQUIRED_CORNERS, ROOT, TOP,
    digest, require, verify,
)


def collect_members(runs, synthesis):
    repair = runs / 'repair_06'
    accepted = repair / 'finish/accepted_view'
    route = accepted / '00-pio-routeacceptance'
    qualification = route / 'qualification'
    gate = repair / 'gates_retry'
    precheck = repair / 'precheck_exact'
    members = {name: accepted / suffix.lstrip('/').removeprefix('accepted_view/')
               for name, suffix in BINDINGS.items()}
    members.update({
        'layout/info.yaml': synthesis / 'info.yaml',
        f'implementation/{TOP}.def': accepted / f'final/def/{TOP}.def',
        f'implementation/{TOP}.odb': accepted / f'final/odb/{TOP}.odb',
        f'implementation/{TOP}.pnl.v': accepted / f'final/pnl/{TOP}.pnl.v',
        'evidence/qualification.json': repair / 'qualified/manifest.json',
        'evidence/clock_audit.json': route / 'exact_clock_sinks.json',
        'evidence/replay.json': qualification / 'replay/manifest.json',
        'evidence/replay.log': qualification / 'replay.log',
        'evidence/report_io_paths.tcl': repair / 'finish/qualification_tools/report_io_paths.tcl',
        'evidence/wire_contacts.json': qualification / 'wire_contacts.json',
        'evidence/gates.xml': gate / 'test/results.xml',
        'evidence/gates_proof.json': gate / 'manifest.json',
        'evidence/precheck.xml': precheck / 'precheck/reports/results.xml',
        'evidence/precheck_proof.json': precheck / 'manifest.json',
        'evidence/lvs.rpt': repair / 'lvs_exact/run/3-netgen-lvs/reports/lvs.netgen.rpt',
        'evidence/lvs_inputs.json': repair / 'lvs_exact/inputs.json',
        'evidence/lvs_metrics.json': repair / 'lvs_exact/run/final/metrics.json',
        'evidence/repair_measurements.json': repair / 'summary.json',
        'evidence/strict_finalization_audit.json': repair / 'strict_finalization/audit.json',
        'evidence/synthesis_inputs.json': synthesis / 'inputs.json',
    })
    for name in ('repair_02', 'repair_04', 'repair_05', 'repair_06'):
        for arm in ('control', 'eco'):
            trial = runs / name / arm
            for path in ('recipe.json', 'audit_recipe.json', 'routed_audit.json',
                         'strict_result.json', 'inputs.json'):
                members[f'evidence/{name}/{arm}/{path}'] = trial / path
            for pattern in ('*-openroad-imemeco/eco_audit.json',
                            '*-openroad-finalizeroutes/finalization_audit.json'):
                path, = (trial / 'run').glob(pattern)
                members[f'evidence/{name}/{arm}/{path.name}'] = path
    members['evidence/matched_control_state.json'] = (
        repair / 'control/run/21-openroad-stapostpnr/state_out.json'
    )
    members['evidence/matched_control_config.json'] = repair / 'control/run/resolved.json'
    return members


def checked_sources(synthesis, precheck_info):
    def names(root):
        return {path.relative_to(root).as_posix()
                for path in (root / 'src').rglob('*') if path.is_file()} | {'info.yaml'}

    source_names = names(synthesis)
    checkout_names = names(ROOT)
    require(source_names == checkout_names,
            f'Synthesis source inventory differs from checkout: {sorted(source_names ^ checkout_names)}')
    for name in sorted(source_names):
        saved = (synthesis / name).read_bytes().replace(b'\r\n', b'\n')
        checkout = (ROOT / name).read_bytes().replace(b'\r\n', b'\n')
        require(saved == checkout, f'Qualified synthesis input differs from checkout: {name}')
    require((synthesis / 'info.yaml').read_bytes().replace(b'\r\n', b'\n')
            == precheck_info.read_bytes().replace(b'\r\n', b'\n'),
            'Prechecked info.yaml differs from synthesis snapshot')
    return {f'source/{name}': synthesis / name for name in source_names}


def build(runs, destination):
    synthesis = runs / 'pio-imem64-20261208-125047/candidate_diag02'
    sources = checked_sources(synthesis, runs / 'repair_06/precheck_exact/project/info.yaml')
    members = collect_members(runs, synthesis)
    members.update(sources)
    parent = json.loads((ROOT / PARENT).read_bytes())
    state = json.loads(members['evidence/extracted_state.json'].read_bytes())['metrics']

    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination) as scratch:
        stage = Path(scratch)
        archive = stage / 'qualified-layout.zip'
        manifest_path = stage / 'manifest.json'
        for path in (archive, manifest_path):
            require(not (destination / path.name).exists(), f'Release file already exists: {path.name}')

        hashes = {}
        with ZipFile(archive, 'x') as bundle:
            for name, path in sorted(members.items()):
                data = path.read_bytes()
                hashes[name] = digest(data)
                entry = ZipInfo(filename=name, date_time=(2026, 12, 9, 0, 0, 0))
                bundle.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=6)
        size = archive.stat().st_size
        require(size < 90_000_000, f'Archive exceeds size limit: {size} bytes')

        manifest = dict(
            schema_version=1, release=RELEASE, status='active', approval_date='2026-12-09',
            scope=parent['scope'], synthesis_parameters=PARAMETERS, clock_period_ns=20,
            fixed_release=parent['fixed_release'],
            prior_qualified_parent={'manifest_path': PARENT,
                                    'gds_sha256': parent['files_sha256'][f'layout/{TOP}.gds']},
            approved_floors_ns=parent['approved_floors_ns'],
            endpoint_floors_ns=parent['endpoint_floors_ns'],
            parent_tie_tolerance_ns=parent['parent_tie_tolerance_ns'],
            slack_ns={corner: {check: state[f'timing__{check}__ws__corner:{corner}']
                               for check in ('setup', 'hold')} for corner in REQUIRED_CORNERS},
            archive=archive.name, archive_sha256=digest(archive.read_bytes()),
            files_sha256=hashes, qualification_bindings=BINDINGS,
        )
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        verify(stage, None)
        archive.rename(destination / archive.name)
        manifest_path.rename(destination / manifest_path.name)
    print(f"{destination / archive.name} | {size} bytes | {len(hashes)} files | {manifest['archive_sha256']}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=Path, default=Path('/home/shane/imem_runs'))
    parser.add_argument('--output', type=Path, default=ROOT / 'releases' / RELEASE)
    args = parser.parse_args()
    try:
        build(args.runs, args.output)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'Build failed: {exc}\n')

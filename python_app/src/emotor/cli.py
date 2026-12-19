"""Command-line interface for scripted performance analyses."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import Configuration, DutyCycleConfiguration
from .performance import compute_performance


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="emotor",
        description="Electric machine performance maps (Python port of the MATLAB app).",
    )
    parser.add_argument("--i-peak-limit", type=float, default=190.0, help="Peak current limit [A]")
    parser.add_argument("--if-limit", type=float, default=6.4, help="Field current limit [A]")
    parser.add_argument("--speed-min", type=float, default=0.0)
    parser.add_argument("--speed-max", type=float, default=5000.0)
    parser.add_argument("--speed-step", type=float, default=250.0)
    parser.add_argument("--torque-step", type=float, default=5.0)
    parser.add_argument("--include-generator", action="store_true")
    parser.add_argument("--quadratic-ac-loss", action="store_true", help="Disable Dowell HF scaling")
    parser.add_argument("--winding-temperature-c", type=float, default=20.0)
    parser.add_argument("--rotor-winding-temperature-c", type=float, default=20.0)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--no-save", action="store_true", help="Do not write CSV output files")
    parser.add_argument("--plots", action="store_true", help="Generate PNG plots")
    parser.add_argument("--duty-cycle", type=Path, default=None, help="Drive-cycle CSV file")
    parser.add_argument("--torque-scale", type=float, default=1.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    overrides = {
        "speed_min": args.speed_min,
        "speed_max": args.speed_max,
        "speed_step": args.speed_step,
        "torque_step": args.torque_step,
        "include_generator": args.include_generator,
        "use_hf_dowell": not args.quadratic_ac_loss,
        "winding_temperature_c": args.winding_temperature_c,
        "rotor_winding_temperature_c": args.rotor_winding_temperature_c,
    }
    if args.output_dir is not None:
        overrides["output_directory"] = args.output_dir
    config = Configuration(**overrides)

    duty_cycle_config = None
    if args.duty_cycle is not None:
        duty_cycle_config = DutyCycleConfiguration(
            drive_cycle_file=args.duty_cycle, torque_scale=args.torque_scale
        )

    result = compute_performance(
        i_peak_limit=args.i_peak_limit,
        if_limit=args.if_limit,
        generate_plots=args.plots,
        include_efficiency=True,
        save_results=not args.no_save,
        configuration=config,
        duty_cycle_configuration=duty_cycle_config,
    )

    print(f"Operating points: {len(result.results)}")
    if result.optimization_stats is not None:
        stats = result.optimization_stats
        print(
            f"Converged: {stats.converged}; recovered with alternate starts: "
            f"{stats.recovered}; non-converged: {stats.non_converged}"
        )
    if not args.no_save:
        print(f"Results saved to: {config.output_directory}")
    if result.duty_cycle_results is not None:
        cycle = result.duty_cycle_results
        print(f"Motoring efficiency: {cycle.motoring_efficiency:.4f}")
        print(f"Regeneration efficiency: {cycle.regeneration_efficiency:.4f}")
        print(f"Total loss energy: {cycle.loss_energy_kwh:.6f} kWh")
        print(f"Out-of-map samples: {cycle.outside_map_count}/{cycle.sample_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

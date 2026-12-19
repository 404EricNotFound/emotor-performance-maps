"""Streamlit dashboard replacing the MATLAB App Designer interface.

Run with::

    streamlit run src/emotor/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

if not __package__:
    # Allow ``streamlit run src/emotor/app.py`` without installing the package.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from emotor import plotting
from emotor.config import Configuration, DutyCycleConfiguration
from emotor.performance import compute_performance

st.set_page_config(page_title="Electric Machine Performance", layout="wide")
st.title("Electric Machine Performance")
st.caption("Configure simulation inputs and explore machine performance maps.")


def _configuration_from_widgets() -> tuple[Configuration, float, float, bool]:
    with st.sidebar:
        st.header("Machine parameters")
        vdc = st.number_input("DC bus voltage [V]", value=750.0)
        pole_pairs = st.number_input("Pole pairs", value=4, min_value=1, step=1)
        reference_speed_rpm = st.number_input("Reference speed [rpm]", value=2500.0)
        rs = st.number_input("Stator R at 20 C [Ohm]", value=40.9e-3, format="%.6f")
        rf = st.number_input("Rotor R at 20 C [Ohm]", value=11.48)
        winding_temperature_c = st.number_input("Stator winding temp [C]", value=20.0)
        rotor_winding_temperature_c = st.number_input("Rotor winding temp [C]", value=20.0)
        i_peak_limit = st.number_input("Current limit [Apeak]", value=190.0)
        if_limit = st.number_input("Field current limit [A]", value=6.4)

        st.header("Simulation parameters")
        speed_min = st.number_input("Minimum speed [rpm]", value=0.0)
        speed_max = st.number_input("Maximum speed [rpm]", value=5000.0)
        speed_step = st.number_input("Speed step [rpm]", value=250.0)
        torque_step = st.number_input("Torque step [Nm]", value=5.0)
        include_generator = st.checkbox("Motor/Generator operation", value=False)
        use_hf_dowell = st.checkbox("Dowell high frequency AC loss scaling", value=True)
        save_results = st.checkbox("Save output CSV files", value=True)

    config = Configuration(
        vdc=vdc,
        rs=rs,
        rf=rf,
        pole_pairs=int(pole_pairs),
        reference_speed_rpm=reference_speed_rpm,
        winding_temperature_c=winding_temperature_c,
        rotor_winding_temperature_c=rotor_winding_temperature_c,
        speed_min=speed_min,
        speed_max=speed_max,
        speed_step=speed_step,
        torque_step=torque_step,
        include_generator=include_generator,
        use_hf_dowell=use_hf_dowell,
    )
    return config, i_peak_limit, if_limit, save_results


def main() -> None:
    config, i_peak_limit, if_limit, save_results = _configuration_from_widgets()

    electromagnetic_tab, duty_cycle_tab, output_tab, files_tab = st.tabs(
        ["Electromagnetic", "Duty cycle", "Output data", "Input files"]
    )

    with electromagnetic_tab:
        st.subheader("Performance analysis")
        if st.button("Run performance analysis", type="primary"):
            with st.spinner("Calculating operating points..."):
                try:
                    result = compute_performance(
                        i_peak_limit=i_peak_limit,
                        if_limit=if_limit,
                        generate_plots=False,
                        save_results=save_results,
                        configuration=config,
                    )
                    st.session_state["result"] = result
                    st.session_state["config"] = config
                except Exception as exc:  # noqa: BLE001 - surface errors in the UI
                    st.error(str(exc))
        result = st.session_state.get("result")
        if result is not None:
            stats = result.optimization_stats
            if stats is not None:
                st.write(
                    f"Converged: {stats.converged}; recovered: {stats.recovered}; "
                    f"non-converged: {stats.non_converged}"
                )
            col1, col2 = st.columns(2)
            with col1:
                st.pyplot(plotting.plot_torque_speed(result.results, result.torque_speed_curve))
            with col2:
                st.pyplot(plotting.plot_efficiency_map(result.results, config))

    with duty_cycle_tab:
        st.subheader("Drive cycle simulation")
        repo_root = Path(__file__).resolve().parents[3]
        default_cycle = repo_root / "data" / "drivecycle" / "WLTP_Class3_drive_cycle.csv"
        cycle_file = st.text_input("Drive cycle CSV", value=str(default_cycle))
        torque_scale = st.number_input("Torque multiplier", value=1.0, min_value=0.0)
        if st.button("Calculate Duty Cycle"):
            with st.spinner("Calculating duty cycle..."):
                try:
                    duty_config = DutyCycleConfiguration(
                        drive_cycle_file=Path(cycle_file), torque_scale=torque_scale
                    )
                    cycle_config = config.model_copy(
                        update={"include_generator": True, "cached_results": None}
                    )
                    cycle_result = compute_performance(
                        i_peak_limit=i_peak_limit,
                        if_limit=if_limit,
                        generate_plots=False,
                        save_results=save_results,
                        configuration=cycle_config,
                        duty_cycle_configuration=duty_config,
                    )
                    st.session_state["duty_cycle_result"] = cycle_result
                except Exception as exc:  # noqa: BLE001
                    st.error(str(exc))
        cycle_result = st.session_state.get("duty_cycle_result")
        if cycle_result is not None and cycle_result.duty_cycle_results is not None:
            cycle = cycle_result.duty_cycle_results
            col1, col2, col3 = st.columns(3)
            col1.metric("Motoring efficiency", f"{cycle.motoring_efficiency:.2%}")
            col2.metric("Regeneration efficiency", f"{cycle.regeneration_efficiency:.2%}")
            col3.metric("Total loss energy", f"{cycle.loss_energy_kwh:.4f} kWh")
            st.write(f"Out-of-map samples: {cycle.outside_map_count}/{cycle.sample_count}")
            st.line_chart(cycle.points.set_index("Time")["Efficiency"] * 100)

    with output_tab:
        st.subheader("Calculated operating points")
        result = st.session_state.get("result")
        if result is not None:
            st.dataframe(result.results)
        else:
            st.info("Run an analysis from the Electromagnetic tab to populate this table.")

    with files_tab:
        st.subheader("Input files")
        st.write(f"Flux map: `{config.flux_map_file}`")
        st.write(f"Torque map: `{config.torque_map_file}`")
        st.write(f"Core-loss map: `{config.core_loss_map_file}`")
        st.write(f"AC-loss map: `{config.ac_loss_map_file}`")
        st.write(f"Output directory: `{config.output_directory}`")


if __name__ == "__main__" or not __package__:
    main()

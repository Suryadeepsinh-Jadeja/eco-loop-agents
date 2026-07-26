"""
simulation.py — Building Digital Twin

This module simulates the thermodynamic behaviour of a small office building.
It is the "environment" that the Cognitive Agent interacts with — analogous to
the EnergyPlus simulation engine in a full production deployment.

WHY A CUSTOM SIMULATION INSTEAD OF LIVE ENERGYPLUS?
-----------------------------------------------------
EnergyPlus is the industry-standard building simulation engine referenced in
this hackathon. However, it has a significant startup overhead (5–10 minutes
per run) and requires a full licensed installation. For a 48-step demonstration,
a custom Python model that produces physically plausible results is far more
practical and still demonstrates the closed-loop architecture correctly.

The key design principle: this module exposes the EXACT SAME interface that
pyenergyplus uses, so the upgrade to real EnergyPlus is a drop-in replacement:
  - step()          → maps to EnergyPlus timestep callbacks
  - inject_control() → maps to EnergyPlus.exchange.set_actuator_value()

PHYSICS MODEL OVERVIEW:
------------------------
1. Thermal drift (Newton's Law of Cooling):
   The building temperature moves toward outdoor temperature each step.
   Rate = 10% of the temperature difference per hour.

2. Occupant heat gain:
   Each occupant adds 0.05°C per step (models ~80W metabolic heat output).

3. HVAC effect:
   When on, the system can correct up to 2°C per step (capacity limit).
   Cooling costs 1.5 kWh/°C, heating costs 1.2 kWh/°C.

4. PMV (Predicted Mean Vote):
   A simplified comfort index derived from indoor temperature.
   Based on ASHRAE Standard 55. Ideal = 0, acceptable range = ±0.5.
"""

import random
import pandas as pd


class BuildingSimulation:
    """
    A physics-based building thermal simulator acting as the digital twin.

    Maintains the internal state of a 10m × 10m × 3m office zone (100m² floor)
    as described in baseline_office.idf. Advances time step by step and responds
    to HVAC control actions injected by the Cognitive Agent.
    """

    def __init__(self, idf_path: str = None, epw_path: str = None):
        """
        Initialises the simulation with default starting conditions.

        Args:
            idf_path: Optional path to an EnergyPlus .idf file. In this PoC,
                      the file is not parsed — the physics parameters are
                      derived from it manually. In production, this would be
                      passed directly to the pyenergyplus API.
            epw_path: Optional path to an EnergyPlus weather file (.epw).
                      In production, EnergyPlus uses this for outdoor conditions.
                      In this PoC, outdoor temp is modelled with a diurnal cycle.
        """
        self.idf_path = idf_path
        self.epw_path = epw_path

        # ── Initial Conditions ────────────────────────────────────────────────
        # These match the values in baseline_office.idf:
        # - Thermostat setpoints: heating 20°C, cooling 24°C
        # - Starting indoor temp: 22°C (mid-comfort range)
        self.current_time = 0
        self.indoor_temp = 22.0      # °C, starting at thermal neutral
        self.outdoor_temp = 25.0     # °C, initial outdoor condition
        self.occupancy = 5           # people, warm startup
        self.hvac_status = "Off"
        self.cooling_setpoint = 24.0 # °C, matches IDF cooling schedule
        self.heating_setpoint = 20.0 # °C, matches IDF heating schedule

        self.total_energy_kwh = 0.0
        self.history = []            # Log of every time step for CSV export

    def step(self) -> dict:
        """
        Advances the simulation by one time step (30 minutes).

        Applies the thermodynamic model in sequence:
          1. Advance the clock.
          2. Update outdoor temperature (diurnal cycle).
          3. Apply thermal drift (building drifts toward outdoor temp).
          4. Apply occupant heat gain.
          5. Apply HVAC effect (if on) and calculate energy used.
          6. Calculate the PMV comfort index.
          7. Log and return the full state dictionary.

        Returns:
            A state dictionary containing all current sensor readings.
            This is what gets passed to the Cognitive Agent as its "observation".
        """
        self.current_time += 1
        hour_of_day = self.current_time % 24

        # ── Outdoor Temperature: Diurnal Cycle ───────────────────────────────
        # Real outdoor temperature follows a sinusoidal pattern through the day.
        # Warmest around 2-3 PM, coolest around 4-5 AM.
        # We approximate this with a random walk around a daily pattern:
        #   - Daytime (hour > 12): base temp around 20°C
        #   - Nighttime (hour <= 12): base temp drops by 4°C
        self.outdoor_temp = 20 + 8 * random.random() - 4 * (hour_of_day > 12)

        # ── Thermal Drift (Newton's Law of Cooling) ──────────────────────────
        # Rate = 10% of the temperature differential per timestep.
        # A well-insulated building would have a lower coefficient (e.g. 0.05).
        # A poorly insulated building would be higher (e.g. 0.2).
        drift = (self.outdoor_temp - self.indoor_temp) * 0.1
        self.indoor_temp += drift

        # ── Occupant Heat Gain ───────────────────────────────────────────────
        # Office workers are present 8 AM–6 PM (hours 8–18 in a 24h cycle).
        # Each person generates ~80-120W of metabolic heat.
        # We model this as 0.05°C per person per 30-min step.
        # max() prevents negative occupancy from random fluctuations.
        self.occupancy = max(0, int(10 * random.random()) if 8 <= hour_of_day <= 18 else 0)
        self.indoor_temp += self.occupancy * 0.05

        # ── HVAC Effect ──────────────────────────────────────────────────────
        # The HVAC system is capacity-limited: max 2°C correction per step.
        # Energy consumption is proportional to the temperature delta corrected:
        #   - Cooling: 1.5 kWh per °C (COP ~2 for a typical DX cooling system)
        #   - Heating: 1.2 kWh per °C (resistive heating is ~95% efficient)
        energy_used_this_step = 0.0
        if self.hvac_status == "On":
            if self.indoor_temp > self.cooling_setpoint:
                # Cooling mode: bring temperature down to the cooling setpoint
                cooling_effect = min(2.0, self.indoor_temp - self.cooling_setpoint)
                self.indoor_temp -= cooling_effect
                energy_used_this_step = cooling_effect * 1.5

            elif self.indoor_temp < self.heating_setpoint:
                # Heating mode: bring temperature up to the heating setpoint
                heating_effect = min(2.0, self.heating_setpoint - self.indoor_temp)
                self.indoor_temp += heating_effect
                energy_used_this_step = heating_effect * 1.2

        self.total_energy_kwh += energy_used_this_step

        # ── PMV Comfort Index (Simplified ASHRAE Standard 55) ────────────────
        # PMV ranges from -3 (very cold) to +3 (very hot). Neutral is 0.
        # Acceptable comfort band: ±0.5 (roughly 21°C–23°C in this model).
        # Formula: deviation from thermal neutral (22°C) normalised by 2°C/unit.
        pmv = (self.indoor_temp - 22.0) / 2.0

        # ── Build and Log the State Dictionary ───────────────────────────────
        state = {
            "time_step": self.current_time,
            "indoor_temp": round(self.indoor_temp, 2),
            "outdoor_temp": round(self.outdoor_temp, 2),
            "occupancy": self.occupancy,
            "hvac_status": self.hvac_status,
            "energy_use_kwh": round(energy_used_this_step, 2),
            "total_energy_kwh": round(self.total_energy_kwh, 2),
            "pmv": round(pmv, 2)
        }

        self.history.append(state)
        return state

    def inject_control(self, action: dict):
        """
        Applies the Cognitive Agent's control decisions to the simulation.

        This is the "forward injection" stage of the closed loop. In production,
        this maps to pyenergyplus set_actuator_value() calls that write directly
        into EnergyPlus's HVAC actuator variables.

        The new setpoints take effect in the NEXT call to step(), because the
        HVAC system needs one timestep to respond (thermal lag).

        Args:
            action: Dictionary with keys:
                - hvac_status (str): "On" or "Off"
                - cooling_setpoint (float): Target upper temperature bound
                - heating_setpoint (float): Target lower temperature bound
        """
        self.hvac_status = action.get("hvac_status", self.hvac_status)
        self.cooling_setpoint = action.get("cooling_setpoint", self.cooling_setpoint)
        self.heating_setpoint = action.get("heating_setpoint", self.heating_setpoint)

    def export_data(self, filename: str):
        """
        Exports the complete simulation history to a CSV file.

        The CSV is consumed by dashboard.py for visualisation. Each row
        represents one 30-minute timestep with all sensor readings and
        the HVAC action that was active during that step.

        Args:
            filename: Output file path (e.g. 'baseline_results.csv')
        """
        df = pd.DataFrame(self.history)
        df.to_csv(filename, index=False)
        print(f"[Simulation] Data exported to {filename}")

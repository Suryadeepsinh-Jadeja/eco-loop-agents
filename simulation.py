import random
import time
import pandas as pd

class BuildingSimulation:
    def __init__(self, idf_path: str = None, epw_path: str = None):
        """
        Initializes the simulation bridge.
        If an idf_path is provided, it can be loaded using eppy.
        For this PoC, we implement a synthetic physics-based thermal model 
        to ensure the closed-loop pipeline runs reliably without crashing, 
        simulating the EnergyPlus runtime.
        """
        self.idf_path = idf_path
        self.epw_path = epw_path
        
        # Initial simulation state
        self.current_time = 0
        self.indoor_temp = 22.0  # Celsius
        self.outdoor_temp = 25.0 # Celsius
        self.occupancy = 5
        self.hvac_status = "Off"
        self.cooling_setpoint = 24.0
        self.heating_setpoint = 20.0
        
        self.total_energy_kwh = 0.0
        self.history = []

    def step(self) -> dict:
        """
        Advances the simulation by one time step (e.g., 1 hour).
        Simulates the thermodynamics of the building.
        """
        self.current_time += 1
        
        # Simulate outdoor temperature fluctuating (diurnal cycle)
        self.outdoor_temp = 20 + 8 * random.random() - 4 * (self.current_time % 24 > 12)
        
        # Thermal dynamics: building drifts towards outdoor temp
        drift = (self.outdoor_temp - self.indoor_temp) * 0.1
        self.indoor_temp += drift
        
        # Occupancy adds heat
        self.occupancy = max(0, int(10 * random.random()) if 8 <= (self.current_time % 24) <= 18 else 0)
        self.indoor_temp += self.occupancy * 0.05
        
        # HVAC system effect
        energy_used_this_step = 0.0
        if self.hvac_status == "On":
            if self.indoor_temp > self.cooling_setpoint:
                # Cooling active
                cooling_effect = min(2.0, self.indoor_temp - self.cooling_setpoint)
                self.indoor_temp -= cooling_effect
                energy_used_this_step = cooling_effect * 1.5 # 1.5 kWh per degree cooled
            elif self.indoor_temp < self.heating_setpoint:
                # Heating active
                heating_effect = min(2.0, self.heating_setpoint - self.indoor_temp)
                self.indoor_temp += heating_effect
                energy_used_this_step = heating_effect * 1.2 # 1.2 kWh per degree heated

        self.total_energy_kwh += energy_used_this_step
        
        # Calculate PMV (Predicted Mean Vote) simplified index for comfort (-3 to +3)
        # Ideal is 0 (approx 22 C)
        pmv = (self.indoor_temp - 22.0) / 2.0
        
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
        Takes the control actions from the AI (Forward Injection)
        and updates the simulation's dynamic set-points.
        """
        self.hvac_status = action.get("hvac_status", self.hvac_status)
        self.cooling_setpoint = action.get("cooling_setpoint", self.cooling_setpoint)
        self.heating_setpoint = action.get("heating_setpoint", self.heating_setpoint)

    def export_data(self, filename: str):
        """Exports the simulation history to a CSV file for the dashboard."""
        df = pd.DataFrame(self.history)
        df.to_csv(filename, index=False)
        print(f"[Simulation] Data exported to {filename}")

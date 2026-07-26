import os
import time
from dotenv import load_dotenv
from simulation import BuildingSimulation
from agent import CognitiveAgent

# Load environment variables (like GROQ_API_KEY)
load_dotenv()

def run_baseline(steps: int = 48) -> str:
    """Runs the simulation without AI intervention (rigid rules)."""
    print("--- Running Baseline Simulation ---")
    sim = BuildingSimulation()
    # Baseline relies on rigid schedules, e.g., HVAC always ON during the day, fixed setpoints
    for step in range(steps):
        # Retrieve state
        state = sim.step()
        
        # Rigid rule: HVAC ON if occupancy > 0, else OFF. Fixed setpoints.
        hvac = "On" if state['occupancy'] > 0 else "Off"
        sim.inject_control({
            "hvac_status": hvac,
            "cooling_setpoint": 22.0,
            "heating_setpoint": 21.0
        })
        
    output_file = "baseline_results.csv"
    sim.export_data(output_file)
    return output_file

def run_ai_closed_loop(steps: int = 48) -> str:
    """Runs the simulation with the AI Agent in the loop."""
    print("--- Running AI Closed-Loop Simulation ---")
    sim = BuildingSimulation()
    agent = CognitiveAgent()
    
    for step in range(steps):
        # 1. Feedback (EnergyPlus -> AI)
        state = sim.step()
        print(f"Step {step+1} State: Temp {state['indoor_temp']}C, Occ: {state['occupancy']}, Energy: {state['energy_use_kwh']}kWh")
        
        # 2. Reasoning (AI evaluates data)
        # 3. Control Actions (AI calculates optimal ECMs)
        action = agent.evaluate_and_control(state)
        print(f"  AI Action: {action}")
        
        # 4. Forward Injection (Inject back to EnergyPlus)
        sim.inject_control(action)
        
        # Add a small delay to respect API rate limits if using Groq
        time.sleep(0.5)

    output_file = "ai_results.csv"
    sim.export_data(output_file)
    return output_file

if __name__ == "__main__":
    print("Initializing Eco-Loop Building Agents...")
    # Run 48 steps (e.g. 48 hours)
    num_steps = 48
    
    baseline_csv = run_baseline(num_steps)
    ai_csv = run_ai_closed_loop(num_steps)
    
    print("\nSimulations completed. To view the dashboard, run:")
    print("streamlit run dashboard.py")

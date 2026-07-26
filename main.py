"""
main.py — Orchestrator for the Eco-Loop Closed-Loop Pipeline

This is the entry point of the system. It runs two back-to-back simulations:
  1. Baseline: A rigid, schedule-driven HVAC strategy (HVAC on when occupied).
  2. AI Closed-Loop: The Cognitive Agent (LLM) makes every HVAC decision dynamically.

Running both with the same initial conditions lets us do a fair side-by-side
comparison of energy consumption and thermal comfort, which is what the dashboard
visualises.
"""

import os
import time
from dotenv import load_dotenv
from simulation import BuildingSimulation
from agent import CognitiveAgent

# Load GROQ_API_KEY from the .env file into the environment.
# python-dotenv reads the .env file and sets os.environ keys before anything else runs.
load_dotenv()


def run_baseline(steps: int = 48) -> str:
    """
    Runs the building simulation using a rigid, occupancy-based HVAC schedule.

    This is the "before AI" scenario that real buildings use today.
    The rule is simple and dumb: if anyone is in the building, blast the HVAC.
    No consideration for how hot or cold it already is, or whether the outdoor
    temperature even requires intervention.

    Args:
        steps: Number of simulation time steps to run. Each step = 30 minutes.
               Default is 48 (24 hours).

    Returns:
        Path to the output CSV file containing the simulation history.
    """
    print("--- Running Baseline Simulation ---")
    sim = BuildingSimulation()

    for step in range(steps):
        state = sim.step()

        # THE BASELINE RULE: HVAC on if anyone is present, off if empty.
        # This is what most commercial buildings do — a fixed schedule with
        # no intelligence about actual thermal conditions.
        hvac = "On" if state['occupancy'] > 0 else "Off"

        # Fixed setpoints — never change throughout the day.
        sim.inject_control({
            "hvac_status": hvac,
            "cooling_setpoint": 22.0,
            "heating_setpoint": 21.0
        })

    output_file = "baseline_results.csv"
    sim.export_data(output_file)
    return output_file


def run_ai_closed_loop(steps: int = 48) -> str:
    """
    Runs the building simulation with the AI Cognitive Agent in the control loop.

    This is the "after AI" scenario. Instead of a rigid rule, the LLM evaluates
    the full thermal state at each step and decides whether the HVAC is actually
    needed — and if so, what the optimal setpoints are.

    The four stages of the loop:
        1. Feedback:  sim.step() → returns current building state.
        2. Reasoning: agent.evaluate_and_control(state) → LLM processes the state.
        3. Action:    Agent returns JSON with hvac_status and setpoints.
        4. Injection: sim.inject_control(action) → applies setpoints to simulation.

    Args:
        steps: Number of simulation time steps. Default 48 (24 hours).

    Returns:
        Path to the output CSV file containing the simulation history.
    """
    print("--- Running AI Closed-Loop Simulation ---")
    sim = BuildingSimulation()
    agent = CognitiveAgent()

    for step in range(steps):
        # Stage 1: Feedback — get the current state of the building
        state = sim.step()
        print(f"Step {step+1} State: Temp {state['indoor_temp']}C, "
              f"Occ: {state['occupancy']}, Energy: {state['energy_use_kwh']}kWh")

        # Stage 2 & 3: Reasoning and Action — LLM decides what to do
        action = agent.evaluate_and_control(state)
        print(f"  AI Action: {action}")

        # Stage 4: Forward Injection — apply the AI's decision to the simulation
        sim.inject_control(action)

        # Rate limiting: Groq's free tier allows ~30 requests/minute.
        # 0.5s sleep = max 2 requests/second = 120 requests/minute (well within limits).
        # Remove this in a production paid-tier deployment.
        time.sleep(0.5)

    output_file = "ai_results.csv"
    sim.export_data(output_file)
    return output_file


if __name__ == "__main__":
    print("Initializing Eco-Loop Building Agents...")

    # 48 steps × 30 min/step = 24 hours of simulated time.
    # This captures one full diurnal temperature cycle and two occupancy cycles.
    num_steps = 48

    baseline_csv = run_baseline(num_steps)
    ai_csv = run_ai_closed_loop(num_steps)

    print("\nSimulations completed. To view the dashboard, run:")
    print("/Library/Developer/CommandLineTools/usr/bin/python3 -m streamlit run dashboard.py")

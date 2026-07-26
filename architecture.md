# Eco-Loop Building Agents: System Architecture

## Overview
This proof-of-concept demonstrates an autonomous closed-loop control pipeline that integrates a building simulation environment with an open-source Large Language Model (LLM) acting as a Cognitive Agent. The goal is to optimize building energy consumption dynamically while maintaining occupant thermal comfort.

## Components

### 1. Simulation Bridge (`simulation.py`)
- Acts as the digital twin and sandbox.
- **Functionality**: Simulates the thermodynamics of a building zone, factoring in outdoor temperature fluctuations, occupancy heat gains, and HVAC energy consumption.
- **Integration Point**: In a full production deployment, this module wraps the `pyenergyplus` API, intercepting the EnergyPlus runtime loops (`callback_begin_zone_timestep_after_init_heat_balance`) to read state and inject setpoints. For this PoC, it runs a self-contained thermodynamic model to ensure robust execution.

### 2. Cognitive Agent (`agent.py`)
- **LLM Selection**: Llama-3.1 8B Instant (via Groq API). This ensures fast, reliable inference compatible with lower-resource machines (like 8GB RAM MacBooks) while adhering to the open-source LLM requirement.
- **Prompt Engineering**: The agent is provided a strict JSON-enforced system prompt. It receives a state vector (Indoor Temp, Outdoor Temp, Occupancy, HVAC Status, Energy Use) and reasons about the next state.
- **Tool-Calling Architecture**: The agent outputs structured JSON representing the exact control measures (ECMs) to take, such as adjusting the `cooling_setpoint` and `heating_setpoint`.
- **Latency Management**: By using Groq, inference latency is minimized. The simulation orchestrator incorporates a slight delay to respect API rate limits. Fallback rule-based heuristics are implemented to prevent simulation crashes if the API is unreachable.

### 3. Orchestration & Communication Bus (`main.py`)
- The central loop that executes the simulation step-by-step.
- Extracts the "Observation" from the simulation, passes it to the Agent, and injects the "Action" back into the simulation environment.
- Logs all state changes and actions to CSV files for visualization.

### 4. Quantitative Dashboard (`dashboard.py`)
- Built with Streamlit and Plotly.
- Visualizes the continuous performance metrics.
- Calculates and proves percentage reductions in total kWh consumed against a static baseline schedule, while verifying that the PMV (Predicted Mean Vote) comfort bounds are respected.

## Data Flow
1. **Feedback**: `SimulationEngine` -> State Dict -> `Orchestrator`
2. **Reasoning**: `Orchestrator` -> JSON Prompt -> `Llama-3 Agent`
3. **Control Actions**: `Llama-3 Agent` -> JSON Action Dict -> `Orchestrator`
4. **Forward Injection**: `Orchestrator` -> Control Dict -> `SimulationEngine` -> Updated HVAC State.

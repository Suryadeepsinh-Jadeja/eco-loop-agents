# Eco-Loop Building Agents

This repository contains the proof-of-concept (PoC) for an autonomous closed-loop building control pipeline.

## Overview
The system uses an open-source Large Language Model (Llama-3 via Groq) as a cognitive engine to dynamically evaluate sensor data (temperatures, occupancy) from a building simulation sandbox. It computes optimal energy conservation measures (ECMs) in real-time, injecting setpoints back into the simulation to balance energy consumption with occupant thermal comfort.

## Architecture
- **Simulation**: A Python-based physics thermodynamic sandbox (compatible with `eppy`/`pyenergyplus` loops) that simulates the building environment, heat loads, and HVAC energy consumption.
- **Agent**: A Groq-powered API connection running an open-source LLM (Llama-3.1 8B Instant), utilizing strict JSON schemas for tool-calling/control actions.
- **Orchestrator**: The central loop syncing the simulation and the LLM agent.
- **Dashboard**: A Streamlit dashboard comparing Baseline vs. AI-Driven performance.

## Setup Instructions

1. **Install Dependencies**
   It is recommended to use a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure API Key**
   The agent requires a Groq API key for fast inference of the open-source Llama-3 model. Groq is used to accommodate resource-constrained local machines (like 8GB RAM laptops) while keeping inference latency under 1 second.
   Create a `.env` file in the root directory:
   ```
   GROQ_API_KEY=your_groq_api_key_here
   ```
   *(Note: If no key is provided, the agent will gracefully fall back to a rule-based mock execution for testing purposes).*

## Running the Closed-Loop System

Run the main orchestrator, which executes both the static baseline and the AI-driven closed-loop pipeline for 48 simulated hours. 
*(Note: Use the absolute path to Apple's Python 3.9 if your system python is managed by Homebrew)*:
```bash
/Library/Developer/CommandLineTools/usr/bin/python3 main.py
```
This will generate two CSV files: `baseline_results.csv` and `ai_results.csv`.

## Launching the Dashboard

To visualize the quantitative savings and thermal comfort metrics:
```bash
/Library/Developer/CommandLineTools/usr/bin/python3 -m streamlit run dashboard.py
```

## Hackathon Deliverables Included
1. **Source Code**: Python orchestration (`main.py`, `agent.py`, `simulation.py`).
2. **Dashboard**: `dashboard.py` (Streamlit).
3. **Architecture Document**: `architecture.md`.

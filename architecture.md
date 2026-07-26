# Eco-Loop Building Agents: System Architecture

## Overview

This document explains the technical architecture of the Eco-Loop closed-loop AI control pipeline. It covers the design decisions, component responsibilities, prompt engineering strategy, and the path from this PoC to a production EnergyPlus deployment.

---

## The Core Problem with Traditional BMS

Standard Building Management Systems use static control logic:

```
IF time >= 09:00 AND time <= 18:00:
    hvac_status = ON
    setpoint = 22.0°C
ELSE:
    hvac_status = OFF
```

This logic is written once and never changes. It cannot adapt to:
- An unusually cold day where the HVAC doesn't need to run even during business hours.
- A meeting room with 20 people generating significant body heat.
- A partial holiday where only 3 people come in.

The result is massive, systematic energy waste.

---

## Architecture: The Closed-Loop Pipeline

The system is built around a four-stage feedback loop that executes once per simulated time step (every 30 minutes):

```
┌─────────────────────────────────────────────────────────────────┐
│                        ORCHESTRATOR                              │
│                          main.py                                 │
│                                                                  │
│   [1] Observe          [2] Reason          [3] Act               │
│                                                                  │
│  ┌────────────┐  state  ┌─────────────┐  action ┌────────────┐  │
│  │ Simulation │ ──────► │  Cognitive  │ ───────► │ Simulation │  │
│  │  (Digital  │         │    Agent    │          │  (inject   │  │
│  │   Twin)    │ ◄────── │ (Llama-3.1) │          │  control)  │  │
│  └────────────┘  next   └─────────────┘          └────────────┘  │
│                  step                                             │
│                    [4] Advance                                    │
└─────────────────────────────────────────────────────────────────┘
```

---

## Component 1: The Building Simulation (`simulation.py`)

### What it does
Acts as the **digital twin** of the physical building. It maintains the internal state of the building (temperature, occupancy, HVAC status) and advances it forward in time using a simplified thermodynamic model.

### Why a custom model instead of live EnergyPlus
EnergyPlus is the correct production tool, but it has a 5–10 minute startup time and requires a full licensed installation. For a 48-step hackathon demonstration, a custom Python model is used instead. It produces physically plausible results using the same mathematical relationships that EnergyPlus uses internally.

### The Physics Model

**Thermal Drift (Newton's Law of Cooling):**
```
drift = (outdoor_temp - indoor_temp) × 0.1
indoor_temp += drift
```
Every hour, the building temperature moves 10% of the way toward the outdoor temperature. This models heat conduction through walls, which is governed by the temperature differential.

**Occupant Heat Gain:**
```
indoor_temp += occupancy × 0.05°C per person
```
Each occupant generates approximately 80–120W of metabolic heat. This models the real-world effect where a crowded room gets noticeably warmer.

**HVAC Cooling/Heating Effect:**
```
IF hvac_status == "On" AND indoor_temp > cooling_setpoint:
    cooling_effect = min(2.0, indoor_temp - cooling_setpoint)
    indoor_temp -= cooling_effect
    energy_used = cooling_effect × 1.5 kWh/°C
```
The HVAC can move a maximum of 2°C per step (capacity limit). Energy consumption is proportional to the temperature delta the system needs to correct.

### The EnergyPlus Production Hook
In production, `simulation.py` would be replaced by the `pyenergyplus` Python API. The interface is intentionally identical:
- `step()` maps to `EnergyPlus.runtime.run_energyplus()` callbacks at `begin_zone_timestep_after_init_heat_balance`
- `inject_control()` maps to `EnergyPlus.exchange.set_actuator_value()` for HVAC setpoint actuators

---

## Component 2: The Cognitive Agent (`agent.py`)

### Why an LLM for HVAC control?
Traditional controllers (PID, rule-based) require manual tuning for every building type and can only respond to conditions they were explicitly programmed for. An LLM brings:
- **Contextual reasoning:** It understands *why* to change a setpoint, not just *when*.
- **Zero-shot adaptation:** It can handle novel situations (e.g., unusual outdoor temperatures) without reprogramming.
- **Explainability:** Every decision comes with a `reasoning` field that can be logged and audited.

### Model Selection: Llama-3.1 8B Instant
We specifically chose this model because:
- **Open source:** Meta released Llama under a permissive license. No proprietary model dependency.
- **Size vs capability:** 8B parameters is the sweet spot for structured JSON reasoning tasks. Larger models add latency without meaningfully improving setpoint decisions.
- **Groq hosting:** The Groq LPU (Language Processing Unit) runs this model at ~200ms per inference, making real-time 30-minute control loops feasible. Running locally on an 8GB MacBook Air would take 10-20 seconds per step.

### Prompt Engineering Strategy

The prompt is designed with two key constraints:

**1. Structured Output Enforcement**
```python
response_format={"type": "json_object"}
```
The Groq API is told to enforce JSON output at the inference level. The LLM cannot respond with plain text even if it wanted to. This prevents parsing failures.

**2. Low Temperature**
```python
temperature=0.1
```
Temperature controls randomness. A value of 0.1 makes the model highly deterministic and consistent — important for a control system where the same inputs should always produce similar outputs. We don't want the AI to be "creative" about temperature setpoints.

**3. Role-based System Prompt**
The system message frames the LLM as a *control system*, not a chatbot:
```
"You are a smart building control system. Output only valid JSON."
```
This conditions the model's response style from the very first token.

### Fallback Logic
If the Groq API is unreachable (network failure, rate limit, etc.), the agent falls back to a deterministic local rule:
```python
hvac = "On" if temp > 24.0 or temp < 20.0 else "Off"
```
This prevents the simulation from crashing mid-run. In a production deployment, this fallback would also be logged as an alert for the building operator.

---

## Component 3: The Orchestrator (`main.py`)

### What it does
The orchestrator is the glue. It runs two separate, identical simulations sequentially:

1. **Baseline Run:** Uses rigid occupancy-based rules. HVAC on if anyone is in the building.
2. **AI Closed-Loop Run:** Uses the `CognitiveAgent` to decide every HVAC action.

Both runs are seeded with the same thermodynamic parameters, so the comparison is fair. Results are exported to CSV for dashboard consumption.

### Why 48 Steps?
48 steps × 30 minutes/step = 24 hours of simulated time. This captures a full diurnal cycle (day/night temperature swing) and two full occupancy cycles (working hours vs. after hours), which is sufficient to demonstrate the energy savings pattern.

---

## Component 4: The Dashboard (`dashboard.py`)

### Why Streamlit?
Streamlit converts Python scripts into interactive web apps with no frontend code. For a hackathon PoC, this lets us build a professional-looking dashboard in the same language as the rest of the system.

### Metrics Calculated

**Energy Savings %:**
```python
savings_pct = (baseline_total_kwh - ai_total_kwh) / baseline_total_kwh × 100
```

**PMV (Predicted Mean Vote) Comfort Index:**
A simplified derivation based on ASHRAE Standard 55:
```python
pmv = (indoor_temp - 22.0) / 2.0
```
A PMV of 0 is thermally neutral. The acceptable comfort band is ±0.5, corresponding to roughly 21°C–23°C in our model.

---

## Component 5: The Building Model (`baseline_office.idf`)

The IDF (Input Data File) is the EnergyPlus format for describing a building's physical properties. Our IDF models:
- **Geometry:** A single 10m × 10m × 3m office zone (100m² floor area).
- **Construction:** Concrete block exterior walls with insulation board, acoustic tile ceiling.
- **Occupancy Schedule:** Up to 10 people, weekdays 8 AM–6 PM, none on weekends.
- **HVAC:** An `IdealLoadsAirSystem` (a perfect, lossless HVAC model used for baseline comparisons in EnergyPlus).
- **Thermostat:** Dual setpoint — 20°C heating, 24°C cooling during occupied hours, setback to 15°C/30°C outside hours.

In a full EnergyPlus deployment, the AI agent would override these static thermostat schedules at each timestep using `set_actuator_value()` calls via the Python API.

---

## Latency Management Strategy

Real-time control has a strict latency budget. With 30-minute timesteps, we have 1,800 seconds between decisions — more than enough. However, Groq's free tier enforces rate limits (~30 requests/minute). We add a 0.5-second sleep between steps to stay well within limits:
```python
time.sleep(0.5)  # Respect Groq free tier rate limits
```
In a production deployment with a paid API tier, this delay would be removed entirely.

---

## Data Flow Summary

```
baseline_office.idf
        │ (describes physics parameters)
        ▼
simulation.py ──── state ────► agent.py ──── JSON action ────► simulation.py
        │                        │
        │                    Groq API
        │                  (Llama-3.1 8B)
        │
        ▼
baseline_results.csv / ai_results.csv
        │
        ▼
dashboard.py ──► Streamlit UI (localhost:8501)
```

---

## Production Upgrade Path

| PoC Component | Production Replacement |
|---|---|
| `simulation.py` custom model | `pyenergyplus` live EnergyPlus runtime |
| Groq free tier API | Dedicated Groq production tier or self-hosted vLLM |
| 48-step manual run | Continuous daemon process with `EnergyPlus.runtime` callbacks |
| CSV file export | Time-series database (InfluxDB, TimescaleDB) |
| Streamlit dashboard | Grafana or custom React dashboard |

"""
agent.py — Cognitive Agent (LLM-based HVAC Controller)

This module is the "brain" of the closed-loop system. It wraps the Groq API
to use Llama-3.1 8B Instant as an autonomous HVAC decision-maker.

WHY AN LLM FOR HVAC CONTROL?
-----------------------------
Traditional controllers (PID loops, rule-based systems) require manual tuning
and can only handle situations they were explicitly programmed for. An LLM brings:

  - Contextual reasoning: understands *why* to change a setpoint, not just *when*.
  - Zero-shot adaptation: handles novel conditions without reprogramming.
  - Explainability: every decision comes with a human-readable 'reasoning' field.

WHY LLAMA-3.1 8B SPECIFICALLY?
-------------------------------
  - Open source (Meta Llama license) — satisfies the hackathon requirement.
  - 8B parameters is the sweet spot for structured JSON reasoning.
  - Groq's LPU runs it at ~200ms latency. Running locally on 8GB RAM would
    take 5-10 seconds per inference step, making real-time control impractical.

WHY GROQ?
----------
  - Speed: Groq's LPU (Language Processing Unit) is purpose-built for LLM inference.
  - Free tier: adequate for a 48-step hackathon simulation.
  - Same API shape as OpenAI, making it easy to swap models if needed.
"""

import os
import json
from groq import Groq


class CognitiveAgent:
    """
    Wraps the Groq API to use Llama-3.1 8B as an autonomous HVAC controller.

    The agent receives a building state dictionary and returns a control action
    dictionary with HVAC status and setpoints. If the LLM is unavailable, it
    automatically falls back to a simple rule-based controller to prevent
    the simulation from crashing.
    """

    def __init__(self):
        # Read the API key from the environment (loaded from .env by main.py).
        # We pass it explicitly rather than relying on the Groq client's own
        # environment lookup, so we can detect a missing key and use fallback logic.
        api_key = os.getenv("GROQ_API_KEY")
        self.client = Groq(api_key=api_key or "no_key_provided")

        # llama-3.1-8b-instant: Meta's open-source 8B model, hosted on Groq.
        # "instant" refers to the quantized/optimised version for fast inference.
        # Note: the older "llama3-8b-8192" model was decommissioned by Groq in 2025.
        self.model = "llama-3.1-8b-instant"

    def evaluate_and_control(self, sensor_data: dict) -> dict:
        """
        Core decision function. Takes real-time sensor data and returns
        optimal HVAC setpoints determined by the LLM.

        The prompt is carefully engineered with:
          1. A clear, single objective: minimize energy, stay between 20–24°C.
          2. All relevant sensor readings in a structured format.
          3. A strict JSON output schema — no free-form text allowed.

        The Groq API is called with:
          - temperature=0.1: Near-deterministic output. We don't want a control
            system to be "creative". Same inputs should produce similar outputs.
          - response_format={"type": "json_object"}: Enforces JSON at the
            inference level. The model cannot produce invalid output.

        Args:
            sensor_data: Dictionary containing indoor_temp, outdoor_temp,
                         occupancy, hvac_status, and energy_use_kwh.

        Returns:
            Dictionary with hvac_status (str), cooling_setpoint (float),
            heating_setpoint (float), and reasoning (str).
        """
        # If no API key was provided, skip the API call entirely.
        # This allows the simulation to run in offline/testing mode.
        if not os.getenv("GROQ_API_KEY"):
            print("[Agent] WARNING: GROQ_API_KEY not set. Using fallback logic.")
            return self._fallback_logic(sensor_data)

        # Build the user prompt with current sensor readings.
        # The system message sets the model's persona as a control system.
        # The user message provides the state and demands a specific JSON format.
        prompt = f"""
You are an autonomous building energy management AI.
Your goal is to minimize energy consumption while keeping the indoor temperature between 20°C and 24°C.

Current Sensor Data:
- Indoor Temperature: {sensor_data.get('indoor_temp', 'N/A')} °C
- Outdoor Temperature: {sensor_data.get('outdoor_temp', 'N/A')} °C
- Current HVAC Status: {sensor_data.get('hvac_status', 'Off')}
- Occupancy: {sensor_data.get('occupancy', 0)} people
- Current Energy Use: {sensor_data.get('energy_use_kwh', 0)} kWh

Based on this data, decide the optimal cooling and heating setpoints, and whether
the HVAC should be on or off. Prioritise turning the HVAC OFF when possible to save energy.
Only turn it ON if the temperature is actually approaching or outside the comfort bounds.

Respond ONLY with a valid JSON object in this exact format:
{{
    "hvac_status": "On" or "Off",
    "cooling_setpoint": <float between 20.0 and 26.0>,
    "heating_setpoint": <float between 18.0 and 22.0>,
    "reasoning": "<one sentence explaining your decision>"
}}
"""

        try:
            response = self.client.chat.completions.create(
                messages=[
                    {
                        "role": "system",
                        "content": "You are a smart building control system. Output only valid JSON."
                    },
                    {
                        "role": "user",
                        "content": prompt,
                    }
                ],
                model=self.model,
                temperature=0.1,           # Low = deterministic, consistent decisions
                response_format={"type": "json_object"}  # Enforce JSON at inference level
            )

            result_text = response.choices[0].message.content
            action = json.loads(result_text)
            return action

        except Exception as e:
            # This catches: network errors, rate limit errors, JSON parse errors.
            # Rather than crashing the simulation, we log the error and fall back
            # to the local rule-based controller for this timestep.
            print(f"[Agent] Error during LLM inference: {e}")
            return self._fallback_logic(sensor_data)

    def _fallback_logic(self, sensor_data: dict) -> dict:
        """
        Emergency fallback controller used when the LLM is unavailable.

        This is intentionally simple: only activate HVAC if the temperature
        has already crossed a comfort boundary. This is more conservative than
        the LLM (which can anticipate boundary crossings) but prevents the
        building from going dangerously hot or cold during an API outage.

        In a production deployment, triggering this fallback would also send
        an alert to the building operator.

        Args:
            sensor_data: Same dictionary as evaluate_and_control().

        Returns:
            A basic control action dictionary.
        """
        temp = sensor_data.get('indoor_temp', 22.0)
        # Only turn on HVAC if temperature is actually outside the comfort band.
        hvac = "On" if temp > 24.0 or temp < 20.0 else "Off"
        return {
            "hvac_status": hvac,
            "cooling_setpoint": 24.0,
            "heating_setpoint": 20.0,
            "reasoning": "Fallback rule-based control executed due to API unavailability."
        }

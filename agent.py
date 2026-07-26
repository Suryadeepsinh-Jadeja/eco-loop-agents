import os
import json
from groq import Groq

class CognitiveAgent:
    def __init__(self):
        # We use Groq for fast inference on Llama-3 to ensure it runs well even with 8GB RAM.
        # Ensure you have GROQ_API_KEY set in your environment variables.
        api_key = os.getenv("GROQ_API_KEY", "mock_key_for_testing")
        self.client = Groq(api_key=api_key)
        self.model = "llama-3.1-8b-instant" # Fast, efficient open-source model

    def evaluate_and_control(self, sensor_data: dict) -> dict:
        """
        Takes real-time sensor data from the simulation and returns optimal setpoints.
        """
        prompt = f"""
You are an autonomous building energy management AI.
Your goal is to minimize energy consumption while keeping the indoor temperature between 20°C and 24°C.
Current Sensor Data:
- Indoor Temperature: {sensor_data.get('indoor_temp', 'N/A')} °C
- Outdoor Temperature: {sensor_data.get('outdoor_temp', 'N/A')} °C
- Current HVAC Status: {sensor_data.get('hvac_status', 'Off')}
- Occupancy: {sensor_data.get('occupancy', 0)} people
- Current Energy Use: {sensor_data.get('energy_use_kwh', 0)} kWh

Based on this data, provide the optimal cooling and heating setpoints, and whether the HVAC should be turned on or off to save energy while maintaining comfort.

Respond ONLY with a valid JSON object in the following format:
{{
    "hvac_status": "On" or "Off",
    "cooling_setpoint": <float>,
    "heating_setpoint": <float>,
    "reasoning": "<brief explanation of your decision>"
}}
"""
        
        # If no API key is provided, return a mock response for testing the loop
        if os.getenv("GROQ_API_KEY") is None:
            print("[Agent] WARNING: GROQ_API_KEY not set. Using fallback logic.")
            return self._fallback_logic(sensor_data)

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
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            result_text = response.choices[0].message.content
            action = json.loads(result_text)
            return action
            
        except Exception as e:
            print(f"[Agent] Error during LLM inference: {e}")
            return self._fallback_logic(sensor_data)
            
    def _fallback_logic(self, sensor_data: dict) -> dict:
        """Simple rule-based fallback if LLM fails or is unavailable."""
        temp = sensor_data.get('indoor_temp', 22.0)
        hvac = "On" if temp > 24.0 or temp < 20.0 else "Off"
        return {
            "hvac_status": hvac,
            "cooling_setpoint": 24.0,
            "heating_setpoint": 20.0,
            "reasoning": "Fallback rule-based control executed due to API unavailability."
        }

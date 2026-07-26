import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import os

st.set_page_config(page_title="Eco-Loop Agents Dashboard", layout="wide")

st.title("Eco-Loop Building Agents: Quantitative Savings Dashboard")
st.markdown("Comparing Baseline operations against AI-driven Closed-Loop Strategy.")

# Load Data
@st.cache_data
def load_data():
    baseline = pd.DataFrame()
    ai = pd.DataFrame()
    
    if os.path.exists("baseline_results.csv"):
        baseline = pd.read_csv("baseline_results.csv")
    if os.path.exists("ai_results.csv"):
        ai = pd.read_csv("ai_results.csv")
        
    return baseline, ai

baseline_df, ai_df = load_data()

if baseline_df.empty or ai_df.empty:
    st.warning("Data not found. Please run `main.py` first to generate the simulation results.")
    st.stop()

# Key Metrics
col1, col2, col3 = st.columns(3)

base_total_energy = baseline_df["total_energy_kwh"].iloc[-1]
ai_total_energy = ai_df["total_energy_kwh"].iloc[-1]
savings_kwh = base_total_energy - ai_total_energy
savings_percent = (savings_kwh / base_total_energy) * 100 if base_total_energy > 0 else 0

base_avg_pmv = baseline_df["pmv"].abs().mean()
ai_avg_pmv = ai_df["pmv"].abs().mean()

with col1:
    st.metric("Total Energy (Baseline)", f"{base_total_energy:.2f} kWh")
with col2:
    st.metric("Total Energy (AI)", f"{ai_total_energy:.2f} kWh", delta=f"-{savings_kwh:.2f} kWh")
with col3:
    st.metric("Energy Savings", f"{savings_percent:.1f}%")

# Comfort Metrics
st.subheader("Thermal Comfort Constraint Monitoring")
st.markdown("Predicted Mean Vote (PMV) should ideally be between -0.5 and +0.5.")
st.write(f"Average Absolute PMV Deviation (Baseline): {base_avg_pmv:.2f}")
st.write(f"Average Absolute PMV Deviation (AI Agent): {ai_avg_pmv:.2f}")

# Charts
st.subheader("Energy Consumption Over Time")
fig_energy = go.Figure()
fig_energy.add_trace(go.Scatter(x=baseline_df["time_step"], y=baseline_df["total_energy_kwh"], mode='lines', name='Baseline Cumulative Energy'))
fig_energy.add_trace(go.Scatter(x=ai_df["time_step"], y=ai_df["total_energy_kwh"], mode='lines', name='AI Cumulative Energy'))
fig_energy.update_layout(xaxis_title="Time Step (Hours)", yaxis_title="Cumulative Energy (kWh)")
st.plotly_chart(fig_energy, use_container_width=True)

st.subheader("Indoor Temperature Control")
fig_temp = go.Figure()
fig_temp.add_trace(go.Scatter(x=baseline_df["time_step"], y=baseline_df["indoor_temp"], mode='lines', name='Baseline Indoor Temp', line=dict(dash='dot')))
fig_temp.add_trace(go.Scatter(x=ai_df["time_step"], y=ai_df["indoor_temp"], mode='lines', name='AI Indoor Temp'))
fig_temp.add_trace(go.Scatter(x=baseline_df["time_step"], y=baseline_df["outdoor_temp"], mode='lines', name='Outdoor Temp', line=dict(color='gray', dash='dash')))
# Add comfort bounds
fig_temp.add_hline(y=24, line_dash="dash", line_color="red", annotation_text="Max Comfort")
fig_temp.add_hline(y=20, line_dash="dash", line_color="blue", annotation_text="Min Comfort")
fig_temp.update_layout(xaxis_title="Time Step (Hours)", yaxis_title="Temperature (°C)")
st.plotly_chart(fig_temp, use_container_width=True)

st.subheader("Action Log")
st.markdown("Below is a sample of the HVAC state decisions over time.")
log_df = pd.DataFrame({
    "Time": ai_df["time_step"],
    "AI_HVAC": ai_df["hvac_status"],
    "Baseline_HVAC": baseline_df["hvac_status"]
})
st.dataframe(log_df.head(20))

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import folium
from streamlit_folium import st_folium
import json

st.set_page_config(page_title="Manila Flood Risk Analytics", layout="wide")

st.markdown("""
<style>
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #F8F9FA;
        border-radius: 12px;
        padding: 15px;
        border: 1px solid #E0E0E0;
        box-shadow: 0 4px 6px rgba(0,0,0,0.05);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:hover {
        transform: translateY(-3px);
        box-shadow: 0 8px 15px rgba(0,0,0,0.1);
        border-color: #BDBDBD;
    }
    h3 {
        margin-top: 0 !important;
        padding-bottom: 10px;
        font-size: 1.2rem !important;
        color: #333;
    }
    .stCaption {
        color: #666;
        font-style: italic;
        padding-top: 10px;
        border-top: 1px solid #eee;
    }
</style>
""", unsafe_allow_html=True)

st.title("🌧️ Manila Flood & Leptospirosis Risk Analyzer")
st.markdown("""
***Leptospirosis Flood Risk Analyzer: Overlaying Flood Maps With Historical Leptospirosis Cases***\n
by **Ricky Andrew A. Montoya, BSIT 3A**
""")

@st.cache_data
def load_and_merge_data():
    try:
        cases = pd.read_csv("manila_cases.csv")
        precip = pd.read_csv("manila_precip_meanDaily.csv")
        dis = pd.read_csv("manila_dis_meanDaily.csv")
        sm = pd.read_csv("manila_sm_meanDaily.csv")
    except FileNotFoundError:
        st.error("❌ Critical Error: Missing CSV files. Please check your folder.")
        st.stop()

    for df in [cases, precip, dis, sm]:
        df['datum'] = pd.to_datetime(df['datum'])

    df_merged = precip.merge(cases, on='datum', how='left')
    df_merged = df_merged.merge(dis, on='datum', how='left')
    df_merged = df_merged.merge(sm, on='datum', how='left')

    df_merged['lepto'] = df_merged['lepto'].fillna(0)
    df_merged = df_merged.sort_values(by='datum')
    
    # Feature Engineering
    df_merged['Month'] = df_merged['datum'].dt.month_name()
    df_merged['Month_Num'] = df_merged['datum'].dt.month
    
    return df_merged

@st.cache_data
def load_map_shape():
    try:
        with open("manila.geojson", "r") as f:
            return json.load(f)
    except FileNotFoundError:
        return None

df = load_and_merge_data()
geo_data = load_map_shape()

min_valid_date = df['datum'].min().date()
max_valid_date = df['datum'].max().date()
default_start = pd.to_datetime("2009-01-01").date()
default_end = pd.to_datetime("2012-01-01").date()

if 'start_date_key' not in st.session_state:
    st.session_state['start_date_key'] = default_start
if 'end_date_key' not in st.session_state:
    st.session_state['end_date_key'] = default_end
if 'min_val_key' not in st.session_state:
    st.session_state['min_val_key'] = 0.0

def show_all_data():
    st.session_state['start_date_key'] = min_valid_date
    st.session_state['end_date_key'] = max_valid_date
    st.session_state['min_val_key'] = 0.0

def reset_defaults():
    st.session_state['start_date_key'] = default_start
    st.session_state['end_date_key'] = default_end
    st.session_state['min_val_key'] = 0.0

st.sidebar.header("Analytics Controls")

c1, c2 = st.sidebar.columns(2)
with c1: st.button("Show All", on_click=show_all_data, use_container_width=True)
with c2: st.button("Reset View", on_click=reset_defaults, use_container_width=True)


env_option = st.sidebar.selectbox(
    "Select Flood Factor:",
    ["precip", "dis", "sm"],
    format_func=lambda x: {"precip":"Rainfall", "dis":"River Discharge", "sm":"Soil Moisture"}[x]
)
labels = {"precip": "Rainfall (mm)", "dis": "Discharge (m³/s)", "sm": "Soil Moisture", "lepto": "Cases"}
selected_label = labels[env_option]

st.sidebar.subheader("Time Period")
start_date = st.sidebar.date_input("Start Date", min_value=min_valid_date, max_value=max_valid_date, key='start_date_key')
end_date = st.sidebar.date_input("End Date", min_value=min_valid_date, max_value=max_valid_date, key='end_date_key')

if start_date > end_date:
    st.sidebar.error("Error: End Date must be after Start Date")
    st.stop()

st.sidebar.subheader("Advanced Settings")
smooth_window = st.sidebar.slider("Smoothing (Days):", 1, 30, 7)
min_val = st.sidebar.number_input(f"Min {selected_label}:", min_value=0.0, step=1.0, key='min_val_key')

df['env_smooth'] = df[env_option].rolling(window=smooth_window).mean()
df['cases_smooth'] = df['lepto'].rolling(window=smooth_window).mean()

mask = (df['datum'].dt.date >= start_date) & (df['datum'].dt.date <= end_date) & (df[env_option] >= min_val)
filtered_df = df.loc[mask]

with st.container(border=True):
    st.subheader("Key Metrics")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Cases", f"{int(filtered_df['lepto'].sum())}")
    col2.metric(f"Avg {selected_label}", f"{filtered_df[env_option].mean():.2f}")
    col3.metric("Peak Daily Cases", f"{int(filtered_df['lepto'].max())}")
    col4.metric("Days Analyzed", len(filtered_df))
    st.caption("Key statistics derived from the filtered dataset period. 'Peak Daily Cases' represents the highest single-day count in this range.")

st.markdown("---")

c_left, c_right = st.columns([2, 1])

with c_left:
    with st.container(border=True):
        st.subheader("Manila Risk Zone")
        m = folium.Map(location=[14.5995, 120.9842], zoom_start=11)
        if geo_data:
            folium.GeoJson(geo_data, name="Manila", style_function=lambda x: {'fillColor': '#3186cc', 'weight': 1, 'fillOpacity': 0.2}).add_to(m)
        
        radius = min(50, filtered_df['lepto'].sum() / 10) if len(filtered_df) > 0 else 1
        folium.CircleMarker([14.5995, 120.9842], radius=radius, color="red", fill=True, popup=f"Cases: {int(filtered_df['lepto'].sum())}").add_to(m)
        st_folium(m, width="100%", height=400)
        st.caption("Geospatial boundary of the study area. The red indicator scales in size based on the total accumulated cases during the selected timeframe.")

with c_right:
    with st.container(border=True):
        st.subheader("Statistical Correlation")
        rename_map = {'precip': 'Rain', 'dis': 'Flow', 'sm': 'Soil', 'lepto': 'Cases'}
        corr_cols = ['precip', 'dis', 'sm', 'lepto']
        corr_matrix = filtered_df[corr_cols].rename(columns=rename_map).corr()
        
        fig_corr = px.imshow(
            corr_matrix, 
            text_auto=True, 
            color_continuous_scale='RdBu_r', 
            labels=dict(color="Correlation")
        )
        fig_corr.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=350)
        st.plotly_chart(fig_corr, use_container_width=True)
        st.caption("Pearson Correlation Coefficient matrix. Darker red indicates a stronger positive relationship (e.g., Rain increases -> Cases increase).")

c3_left, c3_right = st.columns(2)

with c3_left:
    with st.container(border=True):
        st.subheader(f"{selected_label} vs. Cases")
        if len(filtered_df) > 0:
            fig_scat = px.scatter(
                filtered_df, x=env_option, y="lepto", trendline="ols",
                color_discrete_sequence=["#FF4B4B"], opacity=0.6,
                labels={env_option: selected_label, "lepto": "Cases"}
            )
            fig_scat.update_layout(margin=dict(l=0, r=0, t=30, b=0))
            st.plotly_chart(fig_scat, use_container_width=True)
            st.caption("Scatter plot analysis. The regression line (trendline) visualizes whether higher environmental values consistently lead to increased case counts.")
        else:
            st.warning("Insufficient data.")

with c3_right:
    with st.container(border=True):
        st.subheader("Seasonal Trends")
        seasonal_data = filtered_df.groupby('Month_Num')[['lepto', env_option]].mean().reset_index()
        import calendar
        seasonal_data['Month'] = seasonal_data['Month_Num'].apply(lambda x: calendar.month_abbr[x])
        
        fig_season = make_subplots(specs=[[{"secondary_y": True}]])
        fig_season.add_trace(go.Bar(x=seasonal_data['Month'], y=seasonal_data[env_option], name=selected_label, marker_color='#3186cc', opacity=0.3), secondary_y=False)
        fig_season.add_trace(go.Scatter(x=seasonal_data['Month'], y=seasonal_data['lepto'], name="Avg Cases", line=dict(color='#FF4B4B', width=3)), secondary_y=True)
        fig_season.update_layout(margin=dict(l=0, r=0, t=30, b=0), showlegend=False)
        st.plotly_chart(fig_season, use_container_width=True)
        st.caption("Monthly aggregation of data across all selected years. This highlights cyclical patterns, such as the spike in cases during the rainy season.")

with st.container(border=True):
    st.subheader("Historical Timeline Analysis")
    fig_dual = make_subplots(specs=[[{"secondary_y": True}]])
    if smooth_window > 1:
        fig_dual.add_trace(go.Scatter(x=filtered_df['datum'], y=filtered_df['env_smooth'], name=f"{selected_label}", line=dict(color="#3186cc", width=2)), secondary_y=False)
    else:
        fig_dual.add_trace(go.Bar(x=filtered_df['datum'], y=filtered_df[env_option], name=selected_label, marker_color="#3186cc", opacity=0.3), secondary_y=False)

    y_cases = filtered_df['cases_smooth'] if smooth_window > 1 else filtered_df['lepto']
    fig_dual.add_trace(go.Scatter(x=filtered_df['datum'], y=y_cases, name="Cases", line=dict(color="#FF4B4B", width=2)), secondary_y=True)
    
    fig_dual.update_layout(height=400, hovermode="x unified", margin=dict(l=0, r=0, t=30, b=0))
    st.plotly_chart(fig_dual, use_container_width=True)
    st.caption("Dual-axis timeline showing the temporal relationship between environmental triggers (Blue) and disease outbreaks (Red). Use the 'Smoothing' slider to remove noise.")

with st.expander("View Raw Data"):
    st.dataframe(filtered_df)
    csv = filtered_df.to_csv(index=False).encode('utf-8')
    st.download_button("Download Filtered CSV", data=csv, file_name="manila_lepto_data.csv", mime="text/csv")

st.caption("Data Source: [UK Centre for Ecology & Hydrology](https://www.data.gov.uk/dataset/2878048f-e13f-415c-87dc-c5137d9a3062/hydro-epidemiological-data-for-leptospirosis-for-areas-in-brazil-malaysia-philippines-1978-2020)")
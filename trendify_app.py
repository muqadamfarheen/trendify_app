import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from io import StringIO, BytesIO
from datetime import datetime

st.set_page_config(page_title="Trendify — Smart Insights", layout="wide")

st.title("Trendify — Smart Insights for Small Businesses")
st.caption("Upload sales data (date, product, quantity, price, revenue) and get trends, anomalies, and recommendations.")

def parse_dates(df):
    # Try to detect a date-like column
    for col in df.columns:
        try:
            parsed = pd.to_datetime(df[col], errors='coerce', dayfirst=False)
            if parsed.notna().sum() > len(df) * 0.5:
                df[col] = parsed
                df.rename(columns={col: 'date'}, inplace=True)
                return df, 'date'
        except Exception:
            continue
    return df, None

def prepare_sales(df):
    # Ensure revenue exists
    if 'revenue' not in df.columns:
        if 'price' in df.columns and 'quantity' in df.columns:
            df['revenue'] = pd.to_numeric(df['price'], errors='coerce') * pd.to_numeric(df['quantity'], errors='coerce')
        else:
            st.warning("No 'revenue' column and insufficient data to compute it (need price and quantity).")
            df['revenue'] = pd.to_numeric(df.get('revenue', 0), errors='coerce')
    df['revenue'] = pd.to_numeric(df['revenue'], errors='coerce').fillna(0)
    return df

def rolling_trend(series, window=7):
    return series.rolling(window=window, min_periods=1).mean()

def detect_anomalies(series, window=14, z_thresh=3.0):
    # Simple rolling z-score anomaly detection
    rolling_mean = series.rolling(window=window, min_periods=1).mean()
    rolling_std = series.rolling(window=window, min_periods=1).std().replace(0, 1e-9)
    z_scores = (series - rolling_mean) / rolling_std
    anomalies = z_scores.abs() > z_thresh
    return anomalies, z_scores

def summary_insights(df, date_col='date'):
    df = df.sort_values(date_col)
    df['date'] = pd.to_datetime(df['date'])
    # Aggregate daily revenue
    daily = df.groupby(pd.Grouper(key=date_col, freq='D')).agg(revenue=('revenue','sum')).reset_index()
    daily['rolling7'] = rolling_trend(daily['revenue'], window=7)
    # Growth
    if len(daily) >= 2:
        growth = (daily['revenue'].iloc[-1] - daily['revenue'].iloc[-8 if len(daily)>7 else 0]) / (daily['revenue'].iloc[-8 if len(daily)>7 else 0] + 1e-9)
    else:
        growth = 0.0
    anomalies, z = detect_anomalies(daily['revenue'].fillna(0), window=14, z_thresh=3.0)
    return daily, anomalies, z, growth

def recommendations(growth, anomalies_count):
    recs = []
    if growth > 0.05:
        recs.append("Revenue is growing — consider maintaining current pricing and scaling marketing lightly.")
    elif growth < -0.05:
        recs.append("Revenue is declining — consider limited-time promotions or revising product pricing.")
    else:
        recs.append("Revenue is stable — optimize marketing channels and focus on customer retention.")

    if anomalies_count > 0:
        recs.append(f"{anomalies_count} anomalies detected in recent data — check for data issues or one-off events.")

    recs.append("Consider A/B testing price points and tracking conversion per channel.")
    return recs

# Sidebar: Upload
st.sidebar.header("Upload & Settings")
uploaded_file = st.sidebar.file_uploader("Upload CSV / Excel (with date and revenue)", type=['csv','xlsx','xls','json'])
example_btn = st.sidebar.button("Use example dataset")
window = st.sidebar.slider("Rolling window (days) for trend", 3, 30, 7)
z_thresh = st.sidebar.slider("Anomaly Z-threshold", 2, 5, 3)

df = None
if example_btn:
    # create example dataset
    dates = pd.date_range(end=pd.Timestamp.today(), periods=120)
    revenue = (np.sin(np.linspace(0, 10, 120)) * 200 + np.linspace(1000, 1400, 120) + np.random.normal(0,80,120)).clip(min=0)
    df = pd.DataFrame({'date': dates, 'revenue': revenue})
    df.loc[10,'revenue'] *= 0.1  # anomaly drop
    df.loc[80,'revenue'] *= 3.0  # anomaly spike
    st.success("Example dataset loaded.")

if uploaded_file is not None:
    try:
        if uploaded_file.name.lower().endswith('.csv'):
            df = pd.read_csv(uploaded_file)
        elif uploaded_file.name.lower().endswith(('.xls', '.xlsx')):
            df = pd.read_excel(uploaded_file)
        elif uploaded_file.name.lower().endswith('.json'):
            df = pd.read_json(uploaded_file, lines=True)
    except Exception as e:
        st.error(f"Failed to read file: {e}")

if df is None:
    st.info("Upload a dataset or click 'Use example dataset' to try Trendify.")
    st.stop()

# Parse/normalize date column
df, date_col = parse_dates(df)
if date_col is None:
    # ask user to pick
    st.warning("No obvious date column detected. Please select the date column from the dropdown.")
    date_col = st.selectbox("Choose date column", options=list(df.columns))
    df[date_col] = pd.to_datetime(df[date_col], errors='coerce')

df = prepare_sales(df)

# Show raw head
with st.expander("Preview uploaded data (first 10 rows)", expanded=True):
    st.dataframe(df.head(10))

daily, anomalies, z_scores, growth = summary_insights(df, date_col=date_col)
daily['anomaly'] = anomalies.values

# Visuals
st.header("Visual Insights")
col1, col2 = st.columns([2,1])

with col1:
    st.subheader("Daily Revenue & Rolling Trend")
    fig, ax = plt.subplots(figsize=(10,4))
    ax.plot(daily['date'], daily['revenue'], label='daily revenue')
    ax.plot(daily['date'], daily['rolling7'], label=f'rolling mean ({window}d)')
    ax.scatter(daily.loc[daily['anomaly'],'date'], daily.loc[daily['anomaly'],'revenue'], marker='x', s=80, label='anomalies')
    ax.set_xlabel("Date")
    ax.set_ylabel("Revenue")
    ax.legend()
    st.pyplot(fig)

with col2:
    st.subheader("Key Metrics")
    st.metric("Total revenue (period)", f"${daily['revenue'].sum():,.2f}")
    st.metric("Recent growth (approx)", f"{growth*100:.2f}%")
    st.metric("Anomalies detected", int(daily['anomaly'].sum()))

# Anomaly table
st.subheader("Anomalies (if any)")
if daily['anomaly'].any():
    st.dataframe(daily.loc[daily['anomaly'], ['date','revenue']].assign(reason="Check manually"))
else:
    st.write("No major anomalies detected.")

# Recommendations
st.header("Recommendations")
recs = recommendations(growth, int(daily['anomaly'].sum()))
for r in recs:
    st.write("- " + r)

# Download prepared dataset
st.header("Download Prepared Dataset")
buf = BytesIO()
daily.to_csv(buf, index=False)
buf.seek(0)
st.download_button("Download prepared daily summary (CSV)", data=buf, file_name="trendify_prepared_daily.csv", mime="text/csv")

st.write("Built with Pandas and Matplotlib — lightweight and ready to run locally or deploy.")

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from dashboard.charts import depth_chart, hourly_chart, location_chart, magnitude_chart
from dashboard.components import fetch_api, show_live_feed


@st.fragment(run_every=5)
def live_section(live_state):
    """
    Live feed: earthquakes that arrived through the WebSocket.
    """
    st.subheader("Live feed")
    show_live_feed(live_state)


def show_chart(figure):
    st.pyplot(figure)
    plt.close(figure)


@st.fragment(run_every=30)
def history_section(limit, min_magnitude, source):
    """
    Numbers, charts and the table of saved earthquakes (read from the API).
    """
    parameters = {"limit": limit}
    if min_magnitude > 0:
        parameters["min_magnitude"] = min_magnitude
    if source != "All":
        parameters["source"] = source

    statistics = fetch_api("/statistics")
    distribution = fetch_api("/magnitude-distribution")
    earthquakes = fetch_api("/earthquakes", parameters)

    if statistics is None or distribution is None or earthquakes is None:
        st.error("No data right now. The API or PostgreSQL is stopped. Start it with: docker compose up -d")
        return

    earthquakes_df = pd.DataFrame(earthquakes)

    # Summary numbers of the whole database
    columns = st.columns(5)
    columns[0].metric("Earthquakes", f"{statistics['total_earthquakes']:,}", border=True)
    columns[1].metric("Strongest", statistics["maximum_magnitude"], border=True)
    columns[2].metric("Average magnitude", statistics["average_magnitude"], border=True)
    columns[3].metric("Average depth (km)", statistics["average_depth_km"], border=True)
    columns[4].metric("Same event, two sources", statistics["matched_across_sources"], border=True)

    show_chart(location_chart(earthquakes_df))

    left, right = st.columns(2)

    with left:
        show_chart(magnitude_chart(distribution))
    with right:
        show_chart(hourly_chart(earthquakes_df))

    show_chart(depth_chart(earthquakes_df))

    if earthquakes_df.empty:
        st.info("No earthquakes match the filters")
        return

    st.subheader("Newest earthquakes")
    columns = ["event_time", "magnitude", "magnitude_category", "depth_km", "place", "source"]
    st.dataframe(earthquakes_df[columns], hide_index=True, width="stretch")


def show_earthquakes_page(live_state):

    live_section(live_state)

    st.subheader("Saved earthquakes")
    left, middle, right = st.columns(3)
    limit = left.slider("Number of earthquakes", min_value=50, max_value=1000, value=300, step=50)
    min_magnitude = middle.slider("Minimum magnitude", min_value=0.0, max_value=8.0, value=0.0, step=0.5)
    source = right.selectbox("Source", ["All", "usgs", "emsc", "csv"])
    st.caption("The filters change the map, the hourly chart, the depth chart and the table. The other numbers are for all data.")

    history_section(limit, min_magnitude, source)

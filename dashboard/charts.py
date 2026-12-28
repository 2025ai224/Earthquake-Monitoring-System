import matplotlib.pyplot as plt
import pandas as pd

# Red ink for every category. A stronger earthquake is darker.
category_colors = {
    "Minor": "#e8a595",
    "Light": "#dc7b69",
    "Moderate": "#cb4f40",
    "Strong": "#a92f25",
    "Major": "#7d1c17",
    "Great": "#4a0f0d",
}

# Charts look like ink on the paper of the recorder
plt.rcParams.update({
    "figure.facecolor": "#FBF8EA",
    "axes.facecolor": "#FBF8EA",
    "axes.edgecolor": "#6E8478",
    "axes.labelcolor": "#2F4038",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "text.color": "#1D2823",
    "xtick.color": "#42544B",
    "ytick.color": "#42544B",
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": "#CFDCCB",
    "grid.linewidth": 0.6,
    "font.size": 10,
})


def empty_chart(message):
    """
    A chart that only shows a message (used when there is no data yet).
    """
    figure, axis = plt.subplots(figsize=(7, 3.5))
    axis.text(0.5, 0.5, message, ha="center", va="center", fontsize=12)
    axis.set_axis_off()

    return figure


def magnitude_chart(distribution):
    """
    Bar chart: number of earthquakes in each magnitude category.
    """
    if not distribution or sum(distribution.values()) == 0:
        return empty_chart("No earthquakes yet")

    categories = list(distribution.keys())
    counts = list(distribution.values())
    colors = [category_colors.get(category, "#dc7b69") for category in categories]

    figure, axis = plt.subplots(figsize=(7, 3.5))
    bars = axis.bar(categories, counts, color=colors)
    axis.bar_label(bars)
    axis.set_title("Earthquakes by magnitude category")
    axis.set_xlabel("Category")
    axis.set_ylabel("Number of earthquakes")
    figure.tight_layout()

    return figure


def hourly_chart(earthquakes_df):
    """
    Line chart: number of earthquakes per hour.
    """
    if earthquakes_df.empty:
        return empty_chart("No earthquakes yet")

    times = pd.to_datetime(earthquakes_df["event_time"], utc=True)
    per_hour = times.dt.floor("h").value_counts().sort_index()

    figure, axis = plt.subplots(figsize=(7, 3.5))
    axis.plot(per_hour.index, per_hour.values, marker="o", markersize=4, linewidth=2, color="#C22A1E")
    axis.set_title("Earthquakes per hour (UTC)")
    axis.set_xlabel("Hour")
    axis.set_ylabel("Number of earthquakes")
    figure.autofmt_xdate()
    figure.tight_layout()

    return figure


def depth_chart(earthquakes_df):
    """
    Scatter chart: depth against magnitude (depth 0 is at the top).
    """
    if earthquakes_df.empty:
        return empty_chart("No earthquakes yet")

    figure, axis = plt.subplots(figsize=(7, 3.5))
    axis.scatter(earthquakes_df["magnitude"], earthquakes_df["depth_km"], alpha=0.6, s=18, color="#1F6B52")
    axis.invert_yaxis()
    axis.set_title("Depth and magnitude")
    axis.set_xlabel("Magnitude")
    axis.set_ylabel("Depth (km)")
    figure.tight_layout()

    return figure


def location_chart(earthquakes_df):
    """
    Scatter chart of where the earthquakes happened (longitude and latitude).
    Bigger and darker points are stronger earthquakes.
    """
    if earthquakes_df.empty:
        return empty_chart("No earthquakes yet")

    sizes = (earthquakes_df["magnitude"].clip(lower=0) + 1) ** 2 * 3

    figure, axis = plt.subplots(figsize=(9, 4.5))
    points = axis.scatter(
        earthquakes_df["longitude"],
        earthquakes_df["latitude"],
        s=sizes,
        c=earthquakes_df["magnitude"],
        cmap="Reds",
        vmin=-2,
        alpha=0.85,
        edgecolors="#4A0F0D",
        linewidths=0.3,
    )
    axis.set_xlim(-180, 180)
    axis.set_ylim(-90, 90)
    axis.set_title("Where the earthquakes happened")
    axis.set_xlabel("Longitude")
    axis.set_ylabel("Latitude")
    figure.colorbar(points, ax=axis, label="Magnitude")
    figure.tight_layout()

    return figure

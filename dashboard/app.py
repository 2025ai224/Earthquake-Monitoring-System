from html import escape
from pathlib import Path
from urllib.parse import quote

import streamlit as st

from dashboard.components import fetch_api, start_live_listener
from dashboard.demo_page import show_demo_page
from dashboard.earthquakes_page import show_earthquakes_page
from dashboard.pipeline_page import show_containers, show_pipeline_page
from dashboard.viva_page import show_viva_page

# Group members and registration numbers
STUDENTS = {
    "Abdullah Abuzar": "2025-AI-224",
    "Zeeshan Mursaleen": "2025-AI-201",
}

PAGES = ["Home", "Earthquakes", "Pipeline", "Live Demo", "Viva", "About"]

st.set_page_config(page_title="Earthquake Monitoring System", page_icon="🌍", layout="wide")

# session_state remembers the student and the page after every click
state = st.session_state

if "student" not in state:
    state.student = None
    state.page = "Home"


def open_page(page):
    state.page = page


def choose_student(name):
    state.student = name
    state.page = "Home"


def seismograph():
    """
    A line like on a seismograph. Every spike is one of the last earthquakes in the database,
    and its height is the magnitude.
    """
    earthquakes = fetch_api("/earthquakes/latest", {"limit": 60}) or []
    points = ["M0 50"]

    # The newest earthquake is at the right end
    for number, earthquake in enumerate(reversed(earthquakes)):
        x = 10 + number * 1000 / 60
        height = max(earthquake["magnitude"], 0) * 7
        points.append(f"L{x:.0f} 50 L{x + 4:.0f} {50 - height:.0f} L{x + 8:.0f} {50 + height * 0.8:.0f} L{x + 12:.0f} 50")

    points.append("L1020 50")

    if earthquakes:
        strongest = max(earthquakes, key=lambda earthquake: earthquake["magnitude"])
        text = (
            f"The last {len(earthquakes)} earthquakes, newest on the right. "
            f"Tallest: magnitude {strongest['magnitude']}, {strongest['place']}"
        )
    else:
        text = "No earthquakes to draw yet"

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1020 100" preserveAspectRatio="none">'
        f'<path d="{" ".join(points)}" fill="none" stroke="#C22A1E" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>'
    )

    # Streamlit removes svg tags from HTML, so the drawing is given to an img tag
    return (
        f'<div class="recorder"><div class="roll"><img src="data:image/svg+xml,{quote(svg)}" alt="Seismograph line"></div>'
        f"<p>{escape(text)}</p></div>"
    )


def show_welcome():

    names = "".join(f"<span>{name}</span>" for name in STUDENTS)

    st.html(f'''
    <div class="welcome">
      <div class="logo">
        <div class="dial"></div><div class="needle"></div>
        <div class="center">EQ</div>
      </div>
      <div class="welcome-to">Welcome to</div>
      <div class="big-name">EarthquakeWatch</div>
      <div class="tagline">Earthquake Monitoring System</div>
      {seismograph()}
      <div class="names">{names}</div>
    </div>''')

    _, middle, _ = st.columns([1, 1.3, 1])

    with middle:
        name = st.selectbox(
            "Who is giving the viva today?", list(STUDENTS),
            index=None, placeholder="Choose your name"
        )
        st.button(
            "Start", type="primary", width="stretch",
            disabled=name is None, on_click=choose_student, args=[name]
        )


def show_top_bar():

    with st.container(key="nav"):

        columns = st.columns([3.1, 0.9, 1.3, 1.1, 1.25, 0.8, 0.9], vertical_alignment="center")

        columns[0].html(
            '<div class="brand"><i></i><b>EarthquakeWatch</b></div>'
        )

        for column, page in zip(columns[1:], PAGES):
            column.button(
                page,
                type="primary" if page == state.page else "secondary",
                width="stretch", on_click=open_page, args=[page]
            )

    left, right = st.columns([3.2, 1], vertical_alignment="center")

    left.html(
        '<div class="viva"><i></i><em>Viva in progress</em>'
        f"<b>{state.student}</b><small>{STUDENTS[state.student]}</small></div>"
    )
    right.button(
        "Switch student", width="stretch",
        on_click=choose_student, args=[None]
    )

    st.html('<div class="line"></div>')


def card(label, value, note):

    # Every digit gets its own wheel, like in an old counter
    wheels = "".join(f"<s>{digit}</s>" for digit in str(value))

    return (
        f'<div class="card"><em>{label}</em><b>{wheels}</b>'
        f"<span>{note}</span></div>"
    )


def show_home():

    st.html(f'''
    <div class="hero">
      <h1>Earthquakes from two agencies, cleaned by a team of workers, live on one page</h1>
      <p>Python containers fetch the data, RabbitMQ shares the work, PostgreSQL keeps it,
      and Prometheus and Grafana watch the whole system.</p>
      {seismograph()}
    </div>''')

    statistics = fetch_api("/statistics")
    status = fetch_api("/pipeline-status")
    containers = fetch_api("/containers")

    if statistics is None or status is None or containers is None:
        st.warning("Some numbers are missing because a container is stopped. Open the Pipeline page to see which one.")
        return

    workers = containers["workers_connected"]

    st.html(
        '<div class="cards">'
        + card("Earthquakes", f"{statistics['total_earthquakes']:,}", "Saved in PostgreSQL, each one once")
        + card("Strongest", statistics["maximum_magnitude"], "Highest magnitude in the database")
        + card("Workers", workers if workers is not None else "?", f"Connected to RabbitMQ, {containers['workers_expected']} expected")
        + card("Batches done", f"{status['done']:,}", f"{status['failed']} failed, {status['pending']} pending")
        + "</div>"
    )

    st.subheader("All containers right now")
    show_containers(containers)


def show_about():

    st.subheader("How the data moves")
    st.table({
        "Step": ["1. Collect", "2. Stage", "3. Queue", "4. Transform", "5. Store", "6. Stream"],
        "What happens": [
            "The ingestor downloads USGS and EMSC, and reads CSV files from the inbox folder",
            "The raw file is saved unchanged, with one row in the batches table",
            "One small message per batch goes to RabbitMQ",
            "A free worker takes the batch, cleans it and checks it",
            "The worker writes to PostgreSQL. A repeated earthquake updates its old row",
            "Redis tells the API about new earthquakes, and a WebSocket pushes them to this page",
        ],
        "File": [
            "ingestion/scheduler.py", "staging/batch_manager.py", "messaging/rabbitmq_producer.py",
            "workers/worker.py", "database/repository.py", "backend/websocket.py",
        ],
    })

    st.subheader("The data")
    st.markdown(
        "- **USGS**: earthquakes of the last day, from the US Geological Survey\n"
        "- **EMSC**: the latest 100 earthquakes, from the European-Mediterranean Seismological Centre\n"
        "- **CSV**: one month of USGS history, placed in the inbox folder"
    )

    st.subheader("Limits of this project")
    st.markdown(
        "- Everything runs on one computer. If the computer stops, the whole system stops.\n"
        "- The number of workers does not grow by itself. We change it with one command.\n"
        "- Matching USGS with EMSC uses time, distance and magnitude, so an aftershock can be linked by mistake.\n"
        "- Prometheus and Grafana have no volume, so their history is gone when the containers are deleted."
    )

    st.subheader("Group members")
    st.table({"Name": list(STUDENTS), "Registration number": list(STUDENTS.values())})


def main():

    st.html(Path(__file__).parent / "style.css")

    # The live listener is started once and keeps running in the background
    live_state = start_live_listener()

    if state.student is None:
        show_welcome()
        return

    show_top_bar()

    if state.page == "Home":
        show_home()
    elif state.page == "Earthquakes":
        show_earthquakes_page(live_state)
    elif state.page == "Pipeline":
        show_pipeline_page()
    elif state.page == "Live Demo":
        show_demo_page()
    elif state.page == "Viva":
        show_viva_page()
    else:
        show_about()


if __name__ == "__main__":
    main()

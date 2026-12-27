import streamlit as st

from dashboard.viva_choices import show_choices
from dashboard.viva_class import show_class_questions
from dashboard.viva_containers import show_containers_tab
from dashboard.viva_docker import show_docker_tab, show_monitoring_tab
from dashboard.viva_syllabus import show_requirements_tab, show_syllabus_tab


def show_viva_page():

    tabs = st.tabs([
        "1. Containers", "2. Docker", "3. Prometheus and Grafana", "Class questions",
        "What, why, why not", "Sir's requirements", "Syllabus"
    ])
    pages = [
        show_containers_tab, show_docker_tab, show_monitoring_tab, show_class_questions,
        show_choices, show_requirements_tab, show_syllabus_tab
    ]

    for tab, page in zip(tabs, pages):
        with tab:
            page()

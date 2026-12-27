import streamlit as st

from dashboard.viva_code import show_code

# (used, other option, what, why, why not the other, file, text to find, number of lines)
CHOICES = [
    ("Docker Compose", "installing everything by hand",
     "One file that starts 10 services together.", "The project starts the same way on every computer.",
     "Every person would install and set up six programs, and the versions would be different.",
     "docker-compose.yml", "  postgres:", 6),
    ("RabbitMQ", "calling the worker function directly",
     "A queue between the ingestor and the workers.", "Both sides are free: one can stop and the other continues.",
     "A direct call waits until the cleaning is finished, and only one worker could help.",
     "messaging/rabbitmq_config.py", "# Main queue", 9),
    ("Several small workers", "one big worker with threads",
     "The same container, started three times.", "We scale with one number, and a crash stops only one of them.",
     "Threads live in one program, so one crash stops all of them, and in Python they share one interpreter.",
     "docker-compose.yml", "    deploy:", 2),
    ("Acknowledge after saving", "automatic acknowledgement",
     "`basic_ack` is the last step.", "A crash before it means the batch is given to another worker.",
     "With automatic acknowledgement the message is deleted at delivery, and a crash loses the batch.",
     "workers/worker.py", "        mark_done(batch_id)", 3),
    ("Upsert", "a normal INSERT",
     "`INSERT ... ON CONFLICT DO UPDATE`.", "The same batch can be processed again without double rows.",
     "A normal INSERT fails on the second time because of the unique key.",
     "database/repository.py", '"ON CONFLICT (source, source_event_id)', 3),
    ("PostgreSQL", "MongoDB",
     "Two tables with fixed columns.", "Every earthquake has the same columns, and we need a unique key and transactions.",
     "MongoDB is good for records with different shapes. After cleaning, ours all have one shape.",
     "database/schema.sql", "CREATE TABLE IF NOT EXISTS earthquakes", 7),
    ("Redis Pub/Sub", "a second RabbitMQ queue",
     "A channel for live messages.", "A live message is only useful now. If nobody listens, we can forget it.",
     "RabbitMQ would keep live messages that nobody needs later.",
     "realtime/redis_publisher.py", "        message = json.dumps(", 2),
    ("WebSocket", "asking again and again",
     "An open connection from the API to the dashboard.", "New earthquakes appear at once.",
     "Asking every second makes many requests, and most answers are empty.",
     "backend/websocket.py", '@router.websocket("/ws/earthquakes")', 8),
    ("FastAPI", "reading the database in the dashboard",
     "One API for all data.", "The dashboard needs no SQL and no database password.",
     "A change in the table would break the page directly.",
     "backend/routes.py", '@router.get("/statistics")', 4),
    ("cron", "a loop with sleep",
     "cron starts the ingestor every few minutes, and the program exits.", "Every cycle is a fresh start. Sir's slides ask for it too.",
     "In a loop, one bad error or a hanging program stops all later cycles.",
     "docker-compose.yml", "        printenv > /etc/environment", 4),
    ("Pydantic", "many if lines",
     "A class with the rules for one earthquake.", "The rules are in one place and easy to read. We learned it in lecture 9.",
     "Many ifs are long, and it is easy to forget one.",
     "workers/validation.py", "class Earthquake(BaseModel):", 15),
    ("NumPy for matching", "a loop in a loop",
     "One earthquake is compared with all others at once.", "Vectorized code is much faster. We learned it in lecture 3.",
     "Two loops with 1,000 rows each are one million steps in slow Python.",
     "workers/deduplication.py", "        time_gap = ", 3),
    ("Prometheus", "print and logs",
     "Numbers over time from every container.", "We can see speed, queue size and alerts.",
     "Logs tell what happened in one container. They do not show if the system becomes slower.",
     "monitoring/metrics.py", "batches_processed = Counter", 5),
    ("Grafana from files", "clicking the dashboard together",
     "A JSON file that is loaded at the start.", "The dashboard is part of the project, and everybody gets the same one.",
     "A dashboard made by clicking is lost when the container is deleted.",
     "docker-compose.yml", "./monitoring/grafana/provisioning", 2),
]


def show_choices():

    st.write("What did we use, why, and why not the other option?")

    for used, other, what, why, why_not, file_name, code, lines in CHOICES:
        with st.expander(f"{used}, not {other}"):
            st.markdown(f"**What we used:** {what}")
            st.markdown(f"**Why:** {why}")
            st.markdown(f"**Why not {other}:** {why_not}")
            show_code(file_name, code, lines)

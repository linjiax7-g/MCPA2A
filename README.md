# Multi-Agent Customer Service Demo

This repository demonstrates how to combine a Model Context Protocol (MCP) data
service with Google ADK–based agents that collaborate over the A2A protocol. It
contains:

* A SQLite-backed MCP server exposing customer and ticket operations.
* Three ADK/A2A agents (Router, Customer Data, Support) that coordinate to
  handle customer-service scenarios.
* A Jupyter Notebook (`a2a_customer_service_demo.ipynb`) that shows the end-to-end
  workflow and captures sample scenarios.

The project now also includes standalone Python scripts so you can initialize the
database, run the MCP server, and launch A2A agents outside of the notebook.


## Prerequisites

* Python **3.11**
* `pip` and `venv`



## Project Structure

```
.
├── app/
│   ├── __init__.py
│   ├── agents.py                # ADK/A2A agent definitions and runner
│   ├── config.py                # Shared configuration helpers
│   ├── db.py                    # SQLite schema + MCP tool implementations
│   └── mcp_server.py            # Flask-based MCP HTTP/SSE service
├── scripts/
│   ├── init_db.py               # Initialize or reset the SQLite database
│   ├── run_mcp_server.py        # Launch the MCP server
│   └── run_agents.py            # Launch A2A agent services
├── a2a_customer_service_demo.ipynb
├── requirements.txt
├── instruction.md
└── README.md
```


## Environment Setup

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt
```

Create a `.env` file in the repository root:

```
GOOGLE_API_KEY=your_gemini_api_key
# Optional if you plan to tunnel the MCP server
NGROK_AUTHTOKEN=your_token
# Optional custom DB location
# CUSTOMER_SERVICE_DB=/absolute/path/to/customer_service.db
```


## Running the End-to-End System

1. **Initialize (or reset) the database**
   ```bash
   python scripts/init_db.py --reset
   ```

2. **Start the MCP server** (leave this terminal running)
   ```bash
   python scripts/run_mcp_server.py --host 127.0.0.1 --port 5000
   ```

3. **Start the A2A agent services** in a new terminal
   ```bash
   python scripts/run_agents.py --mcp-url http://127.0.0.1:5000/mcp
   ```

4. **Run scenarios**
   * Open `a2a_customer_service_demo.ipynb` in Jupyter/VS Code and execute:
     1. `start_services()` if you prefer the all-in-one notebook run.
     2. The “Manual Scenario” cells at the end of the notebook. Each cell calls
        `run_scenario(...)` for a specific customer-service request. Execute at
        least three distinct scenario cells (e.g., “Task Allocation”,
        “Negotiation/Escalation”, “Multi-Step Coordination”) to satisfy the
        assignment requirement.
   * Ensure you leave a short pause (~20 seconds) between scenario runs to avoid
     hitting the free-tier Gemini API rate limits (HTTP 429/503 responses).

The notebook logs both the router’s output and the agent-to-agent coordination
trace so you can capture evidence of each scenario’s request and response.


## Additional Notes

* The MCP server and agents all run locally by default (`127.0.0.1`). If you need
  to make the MCP service available externally, configure `NGROK_AUTHTOKEN` in
  `.env` and start an ngrok tunnel separately.
* `customer_service.db` is created in the repository root by default. You can
  override the location via the `CUSTOMER_SERVICE_DB` environment variable.
* The A2A agents rely on the `GOOGLE_API_KEY` for calling the Gemini 2.5 Pro
  model. Ensure this variable is present before launching the agents or running
  the notebook.


## Testing & Verification

The `a2a_customer_service_demo.ipynb` notebook includes a “Manual Scenario
Triggers” section with eight ready-to-use scenarios. Running any three of them
demonstrates end-to-end coordination between the router, data agent, and support
agent via the MCP service. The notebook prints:

* The user prompt
* Router output
* A detailed coordination log showing which agent handled which sub-task

These logs can be exported or screenshotted as part of the required deliverable.



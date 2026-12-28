# Caldera Plugin: Debrief

A plugin for [Apache Caldera (Incubating)](https://github.com/apache/caldera)

Debrief is a plugin for gathering overall campaign information and analytics for
operations. It provides a centralized view of operation metadata, network topology
visualization with replay, the techniques and tactics used, and the facts discovered
by the operation. The plugin additionally supports the export of campaign information
and analytics in PDF and JSON format.

## Network Topology Replay

Interactive network topology visualization with progressive replay of operation steps,
subnet grouping, pivot point indicators, and discovered host enumeration.

![Topology Replay](docs/TopologyReplay.png)

## PDF Report Generation

Export campaign analytics as a PDF including campaign metrics, agent details,
tactics & techniques with ATT&CK v18 detection strategy mapping, and step output.

![PDF Report Preview](docs/PDFReportPreview.png)

[View full example PDF](docs/Demo-Operation_Debrief_Example.pdf)

## Features

- **Network Topology Canvas** — Horizontal subnet columns with OS-specific host icons, pivot indicators, and discovered host visualization
- **Operation Replay** — Progressive reveal of hosts and network paths as the operation unfolds, with beacon callback animation
- **Slide-out Host Detail** — Click a host with an agent to see its steps, or a discovered host to see the gathered intel
- **Several Operations** — Add more operations to the selected one: the map, the tabs, the PDF report and the JSON file hold all of them
- **Steps and Facts** — Every step with its command and output, every fact with its value, who found it and what it leads to
- **Order of the Tactics** — The tactics and techniques of an operation one after the other, as its steps ran
- **PDF Report Generation** — Export campaign analytics including the attack path graph, statistics, agents, TTPs, and detection strategies
- **ATT&CK v18 Detection Mapping** — Maps operation techniques to MITRE ATT&CK v18 detection strategies and analytics
- **Dark Theme UI** — Styled tables and cards matching Caldera's purple theme

## Requirements

* The [requirements of the core framework](https://github.com/apache/caldera#requirements), including Node.js to build the web UI
* The Python packages in `requirements.txt`

`svglib` draws the graphs in PDF reports. It is licensed under the LGPL 3.0 and is optional: a PDF report has a note in place of each graph until you install it. The Docker images of Caldera include the other packages.

## Installation

Debrief comes with Caldera and is enabled by default. Install Caldera as described in the [Installation Guide](https://github.com/apache/caldera#installation), then install the Python packages in the Caldera directory, in your virtual environment:

```bash
pip3 install -r plugins/debrief/requirements.txt
```

Start Caldera with `--build` to build the web UI with the page of the plugin:

```bash
python3 server.py --insecure --build
```

Log into http://localhost:8888 and click on the **debrief** plugin in the sidebar.

## Running Tests

```bash
cd caldera/plugins/debrief
pip install pytest pytest-asyncio
python -m pytest tests/ -v
```

## Configuration

Plugin configuration options can be set in `plugins/debrief/conf/default.yml`:

- `reportlab_trusted_hosts` — List of trusted hosts for ReportLab SVG rendering (optional)

[Read the full docs](https://caldera.readthedocs.io/en/latest/Plugin-library.html#debrief)

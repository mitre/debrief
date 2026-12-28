<script setup>
import { inject, ref, onMounted, computed } from "vue";
import { storeToRefs } from "pinia";

const $api = inject("$api");

onMounted(async () => {
  let d3Script = document.createElement("script");
  d3Script.setAttribute(
    "src",
    "/debrief/js/d3.v4.min.js"
  );
  let d4Script = document.createElement("script");
  d4Script.setAttribute(
    "src",
    "/debrief/js/d3-zoom.v1.min.js"
  );
  let graphScript = document.createElement("script");
  graphScript.setAttribute(
    "src",
    "/debrief/js/graph.js"
  );
  document.head.appendChild(d3Script);
  document.head.appendChild(d4Script);
  document.head.appendChild(graphScript);
});
</script>

<style scoped>
caption {
    display: none;
}

#debrief-graph svg,
#copy svg {
    width: 100%;
    height: 100%;
}

#debrief-graph {
    position: relative;
    background-color: black;
    width: 100% !important;
    height: 400px;
    border-radius: 4px;
}

#fact-limit {
    width: 100%;
    margin: auto;
}

#select-operation {
    max-width: 100%;
    margin: 0 auto;
}

#tactic-section {
    width: 100%;
    max-width: 100%;
    margin: auto;
}

div.d3-tooltip {
    position: absolute;
    text-align: left;
    width: auto;
    height: auto;
    padding: 5px;
    font: 12px sans-serif;
    background: #4c0089;
    border: 0px;
    border-radius: 4px;
    pointer-events: none;
}

.graph-controls {
    position: absolute;
}

#tactic-section > .card {
    background-color: #121212;
}

.debrief-choice {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem 0.75rem;
}

.debrief-choice select {
    max-width: 100%;
}

/* A name without a blank can be longer than its line */
.debrief-names,
.debrief-ttp-label,
.debrief-ttp-header,
.modal-card-title {
    overflow-wrap: anywhere;
}

/* The title of a window gets no wider than the window */
.modal-card-title {
    flex-shrink: 1;
}

/* ==================== TOPOLOGY REPLAY ==================== */

.topo-controls {
    padding: 0.5rem 0 0.125rem;
}

.topo-split {
    display: flex;
}

.topo-main-canvas {
    width: 100%;
}

.topo-canvas {
    background: #121212;
    border-radius: 6px;
    overflow: auto;
    box-sizing: border-box;
    min-height: 12rem;
    max-height: var(--size-graph);
    border: 1px solid #2a2a3e;
    position: relative;
    flex: 1;
    min-width: 0;
}

/* The map fills its box, up to a fifth larger than it was drawn. It gets no smaller than that: then its letters could not be
   read, so the box scrolls. */
.topo-svg {
    display: block;
    margin: 0 auto;
    width: max(var(--map-width), min(100%, 1.2 * var(--map-width), (var(--size-graph) - 1rem) * var(--map-shape)));
    height: auto;
}

/* Zone bands */
.topo-zone {
    stroke: #333;
    stroke-width: 1;
}

.topo-zone-label {
    fill: #999;
    font-family: monospace;
}

/* Edges */
.topo-edge {
    stroke: #444;
    stroke-width: 1.5;
    stroke-dasharray: 6 4;
    transition: stroke 0.3s;
}

.topo-edge.is-newest {
    stroke: #cc3311;
    stroke-width: 2.5;
    stroke-dasharray: none;
    filter: drop-shadow(0 0 4px rgba(204, 51, 17, 0.5));
}

.topo-edge.is-lateral {
    stroke-dasharray: 8 4;
}

/* Host nodes */
.topo-host {
    cursor: pointer;
    transition: opacity 0.3s;
}

.topo-host.is-discovered {
    opacity: 0.7;
}

.topo-host.is-discovered:hover {
    opacity: 1;
}

.topo-host-bg {
    fill: #1a1a2e;
    stroke: #555;
    stroke-width: 1.5;
    transition: all 0.3s;
}

.topo-host.is-compromised .topo-host-bg {
    fill: #1e1e32;
    stroke: #888;
}

.topo-host.is-active .topo-host-bg {
    stroke: #cc3311;
    stroke-width: 2.5;
}

.topo-host.is-visited .topo-host-bg {
    stroke: #750b20;
    stroke-width: 2;
}

.topo-host.is-discovered .topo-host-bg {
    stroke-dasharray: 4 3;
    stroke: #555;
}

.topo-glow {
    fill: none;
    stroke: #cc3311;
    stroke-width: 2;
    opacity: 0.5;
    animation: topoGlow 1.2s ease-in-out infinite alternate;
}

@keyframes topoGlow {
    from { opacity: 0.3; r: 22; }
    to { opacity: 0.7; r: 26; }
}

.topo-beacon-trail {
    pointer-events: none;
}

.topo-beacon {
    filter: drop-shadow(0 0 4px rgba(68, 170, 153, 0.8));
}

.topo-beacon-dot {
    filter: drop-shadow(0 0 6px rgba(68, 170, 153, 0.9));
    pointer-events: none;
}

/* Legend row above canvas */
.topo-legend-row {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 0.25rem 1rem;
    padding: 0.4rem 0.75rem;
    margin-bottom: 0.25rem;
}

.topo-legend-item {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    font-size: var(--size-letter-small);
    color: #aaa;
}

.topo-legend-dot {
    width: 1rem;
    height: 1rem;
    border-radius: 50%;
    display: inline-block;
    box-sizing: border-box;
}

.topo-legend-found {
    border: 2px solid #777;
    display: flex;
    align-items: center;
    justify-content: center;
    line-height: 1;
}

.topo-pivot-ring {
    pointer-events: none;
}

.topo-host-icon {
    pointer-events: none;
    filter: invert(1) brightness(2);  /* make black SVGs white */
}

.topo-host.is-discovered .topo-host-icon {
    opacity: 0.7;
    filter: invert(1) brightness(1.5);
}

.topo-host-label {
    fill: #ccc;
    font-weight: 500;
}

/* The letters on the screen. The picture for the report has its own. */
.topo-canvas text {
    font-size: var(--size-letter-small);
    pointer-events: none;
}

/* A line that comes to a name ends before it and goes on behind it */
.topo-canvas .topo-host-label,
.topo-canvas .topo-host-ip {
    paint-order: stroke;
    stroke: #121212;
    stroke-linejoin: round;
    stroke-width: 8;
}

.topo-badge circle {
    transition: fill 0.2s;
}

/* Slide-out detail panel */
.topo-detail {
    width: var(--size-beside);
    box-sizing: border-box;
    flex-shrink: 0;
    background: #1a1a2e;
    border-left: 1px solid #333;
    border-radius: 0 6px 6px 0;
    padding: 0.75rem;
    overflow-y: auto;
    max-height: var(--size-graph);
    overflow-wrap: anywhere;
}

.topo-detail .delete {
    flex: none;
}

.debrief-choice .tag,
.topo-detail .tag {
    max-width: 100%;
    height: auto;
    min-height: 2em;
    white-space: normal;
    overflow-wrap: anywhere;
}

.topo-detail-header {
    padding-bottom: 8px;
    margin-bottom: 8px;
    border-bottom: 1px solid #333;
}

.topo-detail-section {
    margin-top: 10px;
}

.topo-step {
    padding: 4px 8px;
    margin-bottom: 2px;
    border-radius: 4px;
    background: #121212;
    cursor: pointer;
    transition: background 0.15s;
}

.topo-step:hover {
    background: #1e1e32;
}

.topo-step-dot {
    width: 0.5rem;
    height: 0.5rem;
    border-radius: 50%;
    display: inline-block;
    flex-shrink: 0;
}

.topo-step-name {
    flex: 1 1 0;
    min-width: 0;
    margin: 0 0.5rem;
}

.topo-step-tactic {
    font-size: var(--size-letter-small);
    max-width: 45%;
    min-width: 3rem;
    text-align: right;
}

.topo-step-dot.is-success { background: #44AA99; }
.topo-step-dot.is-danger { background: #CC3311; }
.topo-step-dot.is-info { background: cornflowerblue; }
.topo-step-dot.is-dark { background: #333; }
.topo-step-dot.is-warning { background: #FFB000; }

.topo-step-detail {
    margin-top: 4px;
    padding-top: 4px;
    border-top: 1px solid #222;
}

.topo-intel {
    padding: 2px 0;
}

.replay-pre {
    background: #0d0d1a;
    color: #ccc;
    font-size: var(--size-letter-small);
    padding: 0.4rem 0.6rem;
    border-radius: 4px;
    max-height: 10rem;
    overflow: auto;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}

/* ==================== REDESIGNED TABS & TABLES ==================== */

.debrief-tabs ul {
    border-bottom-color: #333;
}

.debrief-tabs li a {
    color: #888;
    border-bottom-color: transparent;
    transition: color 0.2s;
}

.debrief-tabs li a:hover {
    color: #ccc;
    border-bottom-color: #555;
}

.debrief-tabs li.is-active a {
    color: #fff;
    border-bottom-color: #8b00ff;
}

.debrief-tab-content {
    padding: 12px 0;
}

/* Custom dark table. It gets no narrower than its words need, its frame scrolls instead. */
.debrief-table {
    width: 100%;
    min-width: var(--size-table);
    border-collapse: separate;
    border-spacing: 0;
    font-size: 0.85rem;
    border-radius: 6px;
    overflow: hidden;
}

.debrief-table thead th {
    background: #4c0089;
    color: #fff;
    font-weight: 600;
    font-size: var(--size-letter-small);
    text-transform: uppercase;
    letter-spacing: 0.5px;
    padding: 0.5rem 0.75rem;
    border: none;
}

.debrief-table tbody tr {
    background: #1a1a2e;
    transition: background 0.15s;
}

.debrief-table tbody tr:nth-child(even) {
    background: #16162a;
}

.debrief-table tbody tr:hover {
    background: #252540;
}

/* An ordinary word stays whole, a very long one breaks */
.debrief-table td {
    max-width: var(--size-col);
    overflow-wrap: break-word;
    padding: 0.4rem 0.75rem;
    border: none;
    border-bottom: 1px solid #222;
    color: #ccc;
    vertical-align: middle;
}

/* The name of a fact is one long word */
.debrief-table .debrief-fact {
    max-width: var(--size-field);
}

.debrief-table .debrief-time {
    white-space: nowrap;
}

/* The pictures are black */
.debrief-platform {
    display: block;
    min-width: 1rem;
    max-width: 1rem;
    height: 1rem;
    filter: invert(1);
}

/* The tactics one after the other */
.debrief-order {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin: 0;
    list-style: none;
}

.debrief-order li {
    max-width: min(100%, var(--size-col));
    padding: 0.25rem 0.75rem;
    background: #1a1a2e;
    border-left: 0.25rem solid #8b45c6;
    border-radius: 0.25rem;
}

.debrief-order-tactic {
    color: #fff;
    font-weight: 600;
    text-transform: capitalize;
    overflow-wrap: anywhere;
}

/* TTP Cards Grid */
.debrief-ttp-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, var(--size-field)), 1fr));
    gap: 12px;
}

.debrief-ttp-card {
    background: #1a1a2e;
    border-radius: 6px;
    border: 1px solid #2a2a3e;
    overflow: hidden;
}

.debrief-ttp-header {
    background: #4c0089;
    color: #fff;
    padding: 8px 12px;
    font-weight: 600;
    font-size: 0.85rem;
    text-transform: capitalize;
}

.debrief-ttp-body {
    padding: 10px 12px;
}

.debrief-ttp-section {
    margin-bottom: 8px;
}

.debrief-ttp-section:last-child {
    margin-bottom: 0;
}

.debrief-ttp-label {
    font-size: var(--size-letter-small);
    color: #888;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    margin-bottom: 4px;
}

.debrief-ttp-item {
    font-size: 0.85rem;
    padding: 0.125rem 0;
    color: #ccc;
    overflow-wrap: anywhere;
}

.debrief-ttp-item .tag {
    max-width: 100%;
    height: auto;
    min-height: 1.5em;
    white-space: normal;
}

/* ==================== WINDOWS ==================== */

.modal-card-body h5 {
    font-size: 1rem;
}

.modal-card-body pre {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}

.modal-card-body td {
    overflow-wrap: anywhere;
}

.modal-card-foot .level {
    width: 100%;
}

.debrief-upload,
.debrief-upload .file-label {
    font-size: var(--size-letter-small);
}

.debrief-logo {
    max-width: 100%;
    max-height: var(--size-list);
    min-height: 1rem;
}

.debrief-move {
    background: none;
    border: none;
    padding: 0.125rem 0.375rem;
    color: inherit;
    cursor: pointer;
}
</style>

<script>
import { toast } from "bulma-toast";
import { b64DecodeUnicode } from "@/utils/utils";
import { useDialog } from "@/utils/dialog";

// How the map is laid out, in its own units. A host needs its circle, then its name and its address below it.
const MAP = {
    letter: 14,                 // no window gives the letters, --size-letter-small, a larger value
    margin: 16, gap: 10,        // around the map, and between two networks
    head: 28,                   // a network begins with its address
    least: 160, most: 320,      // how wide a network can be. A longer name ends in three dots
    name: 20, address: 36, below: 52, // from the edge of a circle down to its name, its address and the next circle
    many: 5, dot: 10, row: 28,  // more hosts than that were only found: then each is a small circle with its name beside it
};

export default {
  inject: ["$api"],
  data() {
    return {
        operations: [],
        selectedOperationId: '',
        otherOperationIds: [], // shown together with the selected one
        activeTab: 'stats',

        stats: [],
        agents: [],
        steps: [],
        tacticsAndTechniques: [],
        facts: null, // until the answer is here

        showCommandModal: false,
        command: '',
        commandOutput: '',
        commandAbilityName: '',
        commandLinkId: '',

        showGraphSettingsModal: false,
        graphOptionLabels: true,
        graphOptionIcons: true,
        graphOptionSteps: true,

        showReportModal: false,
        reportSections: [],
        activeReportSections: [],
        hasSections: false,
        useCustomLogo: false,
        logoFilename: '',
        logoUpload: null,
        logos: [],
        hasLogos: false,
        saidFailures: new Set(),

        selectedGraphType: 'attackpath',
        nodesOrderedByTime: {},
        showGraphLegend: true,
        isGraphPlaying: false,
        graphInterval: null,

        // Replay tab
        replayCursor: -1,
        replayPlaying: false,
        replaySpeed: 600,
        replayInterval: null,
        replayExpandedIdx: -1,
        replayHoverIdx: -1,

        // Topology
        topoData: null,
        topoSelectedHost: null,
        topoActiveHost: null,
        topoVisitedHosts: new Set(),
        topoRevealedHosts: new Set(),
        topoNewestEdge: -1,
        topoBeaconEdges: new Set(),
        topoBeaconDotT: {},  // edgeIdx -> t value (0=source, 1=target)
        topoBeaconDotColor: '#44AA99',  // current beacon dot color (green=success, red=failure)
        topoCommandEdges: new Set(),    // edges with an active command dot (C2→host)
        topoCommandDotT: {},            // edgeIdx -> t value for command dot
        topoExpandedStep: null,
        topoStepCounts: {},
        topoShowAll: false,    // true = static full view, false = progressive replay
        topoIsForReport: false, // then each network is as wide as its longest name: in the report nobody can ask for the rest
    };
  },
  created() {
    const page = this;
    useDialog({ get value() { return page.$refs.commandWindow; } }, () => this.showCommandModal, () => { this.showCommandModal = false; });
    useDialog({ get value() { return page.$refs.reportWindow; } }, () => this.showReportModal, () => { this.showReportModal = false; });
    this.initPage();
  },
  mounted() {
    // The panel, the menu or the window takes room from the map: the chosen host stays in sight
    this._mapWatcher = new ResizeObserver(() => this.topoSelectedHost && this.topoShow(this.topoSelectedHost.id));
    this._mapWatcher.observe(this.$refs.topoMainCanvas);
  },
  beforeUnmount() {
    this._mapWatcher?.disconnect();
    clearInterval(this._refreshTimer);
  },
  watch: {
    // The map can be larger than its box: what happens stays in sight
    topoData() { this.topoShow('c2'); },
    topoActiveHost(id) { this.topoShow(id); },
  },
  methods: {
    initPage() {
            // What does not come now is asked for again: the server may only be starting
            this._refreshTimer = setInterval(() => this.readLists(), 5000);
            this.readLists();
        },

        // The operations change while the page is open. The sections and the logos are asked for until they have come
        readLists() {
            this.readOperations();
            if (!this.hasSections) this.readSections();
            if (!this.hasLogos) this.readLogos();
        },

        readOperations() {
            const failure = "Error getting operations";
            const asked = this._operationsAsked = (this._operationsAsked ?? 0) + 1;
            this.$api.get('/api/v2/operations').then((operations) => {
                if (asked < this._operationsShown) return; // a late answer to an earlier question
                this._operationsShown = asked;
                this.operations = operations.data;
                this.saidFailures.delete(failure);
            }).catch((error) => this.sayOnce(failure, error));
        },

        readSections() {
            this.$api.get('/api/v2/plugins/debrief/sections').then((data) => {
                if (this.hasSections) return; // a late answer to an earlier question: what somebody has chosen since stays
                this.reportSections = data.data.report_sections;
                this.hasSections = true;
                this.initReportSections();
            }).catch((error) => this.hasSections || this.sayOnce("Error getting report sections", error));
        },

        readLogos() {
            this.$api.get('/api/v2/plugins/debrief/logos').then((data) => {
                // Somebody can have uploaded one while the answer was on its way
                this.logos = [...new Set([...data.data.logos, ...this.logos])];
                this.hasLogos = true;
            }).catch((error) => this.hasLogos || this.sayOnce("Error getting logos", error));
        },

        // The page asks every few seconds. While no answer comes, one message is enough
        sayOnce(message, error) {
            console.error(error);
            if (this.saidFailures.has(message)) return;
            this.saidFailures.add(message);
            toast({
              message,
              type: "is-danger",
              dismissible: true,
              pauseOnHover: true,
              duration: 2000,
              position: "bottom-right",
            });
        },

        initReportSections() {
            const BASE_ORDERING = [
                "main-summary",
                "statistics",
                "agents",
                "attackpath-graph",
                "steps-graph",
                "tactic-graph",
                "technique-graph",
                "fact-graph",
                "tactic-technique-table",
                "steps-table",
                "facts-table"
            ];
            this.reportSections.sort((a, b) => {
                let aIndex = BASE_ORDERING.indexOf(a.key);
                let bIndex = BASE_ORDERING.indexOf(b.key);
                return aIndex - bIndex;
            });
            this.activeReportSections = this.reportSections.map((section) => section.key);
        },

        // The selected operation comes first
        shownOperationIds() {
            return [this.selectedOperationId, ...this.otherOperationIds].filter(Boolean);
        },

        addOperation({ target }) {
            this.otherOperationIds.push(target.value);
            target.value = ''; // the list says again what it is for
            this.loadOperation();
        },

        takeOutOperation(id) {
            this.otherOperationIds = this.otherOperationIds.filter((other) => other !== id);
            this.loadOperation();
        },

        loadOperation() {
            const ids = this.shownOperationIds();
            if (!ids.length) return;
            const isLate = () => ids.join() !== this.shownOperationIds().join(); // somebody has chosen other operations since
            this.$api.post('/api/v2/plugins/debrief/report', { operations: ids }).then((data) => {
                if (isLate()) return;
                data = data.data;
                this.stats = data.operations;
                this.agents = data.agents;

                this.steps = [];
                this.stats.forEach((stat) => {
                    stat.chain.forEach((c) => {
                        this.steps.push({ ...c, operation_id: stat.id, operation_name: stat.name });
                    });
                });

                Object.keys(data.ttps).forEach((tactic) => {
                    data.ttps[tactic].steps = Object.keys(data.ttps[tactic].steps).map((op) => {
                        return {
                            operation: op,
                            abilities: data.ttps[tactic].steps[op]
                        }
                    })
                })
                this.tacticsAndTechniques = data.ttps;

                // Load topology data — start with only C2 visible
                this.topoSelectedHost = null;
                this.topoRevealedHosts = new Set(['c2']);
                this.topoVisitedHosts = new Set();
                this.topoActiveHost = null;
                this.topoNewestEdge = -1;

                this.topoCommandEdges = new Set();
                this.topoCommandDotT = {};
                this.topoStepCounts = {};
                this.topoShowAll = false;
                this.replayCursor = -1;
                this.$api.get(`/api/v2/plugins/debrief/topology?operations=${ids.join()}`).then((topo) => {
                    if (!isLate()) this.topoData = topo.data;
                    // Only C2 visible — press play to start revealing
                }).catch((error) => {
                    console.error(error);
                    toast({
                      message:
                      "Error loading the network map",
                      type: "is-danger",
                      dismissible: true,
                      pauseOnHover: true,
                      duration: 2000,
                      position: "bottom-right",
                    });
                });

                this.facts = null;
                this.$api.get(`/api/v2/plugins/debrief/graph?type=fact&operations=${ids.join()}`).then((graph) => {
                    if (!isLate()) this.facts = this.readFacts(graph.data);
                }).catch((error) => {
                    console.error(error);
                    toast({
                      message:
                      "Error loading the facts",
                      type: "is-danger",
                      dismissible: true,
                      pauseOnHover: true,
                      duration: 2000,
                      position: "bottom-right",
                    });
                });
            }).catch((error) => {
                toast({
                  message:
                  "Error loading operation",
                  type: "is-danger",
                  dismissible: true,
                  pauseOnHover: true,
                  duration: 2000,
                  position: "bottom-right",
                });
                console.error(error);
            })
        },

        // The facts of the graph, each with the facts that it leads to and the name of its operation
        readFacts({ nodes, links }) {
            const known = new Map(nodes.map((node) => [node.id, node]));
            const targets = new Map(nodes.map(({ id }) => [id, []]));
            links.forEach(({ source, target, edge }) => targets.get(source).push({ edge, fact: known.get(target) }));
            return nodes.filter(({ type }) => type === 'fact').map((fact) => (
                { ...fact, leadsTo: targets.get(fact.id), operation_name: known.get(fact.operation).name }
            ));
        },

        getStatusName(status) {
            if (status === 0) {
                return 'success';
            } else if (status === -2) {
                return 'discarded';
            } else if (status === 1) {
                return 'failure';
            } else if (status === 124) {
                return 'timeout';
            } else if (status === -3) {
                return 'collected';
            } else if (status === -4) {
                return 'untrusted';
            } else if (status === -5) {
                return 'visibility';
            }
            return 'queued';
        },

        showCommand(id, operationId, abilityName) {
            this.commandAbilityName = abilityName;
            this.commandLinkId = id;
            this.$api.get(`/api/v2/operations/${encodeURIComponent(operationId)}/links/${encodeURIComponent(id)}/result`).then((data) => {
                if (id !== this.commandLinkId) return; // a late answer: somebody has opened another step since
                if (data.data) {
                    try {
                        this.command = data.data.link.command;
                        this.commandOutput = JSON.parse(b64DecodeUnicode(data.data.result));
                    } catch (error) { // occurs when data is not JSON
                        this.commandOutput = '';
                        console.error(error);
                        toast({
                          message:
                          "Error getting command and/or command results.",
                          type: "is-danger",
                          dismissible: true,
                          pauseOnHover: true,
                          duration: 2000,
                          position: "bottom-right",
                        });
                    }
                } else {
                    this.command = 'No command to display';
                    this.commandOutput = '';
                }
                this.showCommandModal = true;
            }).catch((error) => {
                console.error(error);
                toast({
                  message:
                  "Error getting command and/or command results.",
                  type: "is-danger",
                  dismissible: true,
                  pauseOnHover: true,
                  duration: 2000,
                  position: "bottom-right",
                });
            });
        },

        moveReportSectionOrder(index, toIndex) {
            if (toIndex < 0 || toIndex >= this.reportSections.length) return;

            let temp = this.reportSections[index];
            this.reportSections[index] = this.reportSections[toIndex];
            this.reportSections[toIndex] = temp;

            let sortedActiveSections = this.activeReportSections;
            this.activeReportSections = this.reportSections.map((section) => section.key).filter((section) => sortedActiveSections.includes(section));
        },

        toggleReportSection(section) {
            let index = this.activeReportSections.indexOf(section);
            index >= 0 ? this.activeReportSections.splice(index, 1) : this.activeReportSections.push(section);
        },
        selectAllReportSections() {
            this.activeReportSections = this.reportSections.map(s => s.key);
        },
        deselectAllReportSections() {
            this.activeReportSections = [];
        },

        toggleLegend() {
            this.showGraphLegend = !this.showGraphLegend;
            document.querySelectorAll('.legend').forEach((legend) => {
                legend.style.display = (this.showGraphLegend ? 'block' : 'none');
            });
        },

        uploadLogo(el) {
            if (el.target.files.length === 0) return;

            let formData = new FormData()
            const file = this.logoUpload = el.target.files[0];
            formData.append('header-logo', file)
            this.$api.post('/api/v2/plugins/debrief/logo', formData, false).then((data) => {
                data = data.data;
                this.logos.push(data.filename);
                if (file === this.logoUpload) this.logoFilename = data.filename; // else somebody has chosen another one since
            }).catch((error) => {
                console.error(error);
                toast({
                  message:
                  "Error uploading file",
                  type: "is-danger",
                  dismissible: true,
                  pauseOnHover: true,
                  duration: 2000,
                  position: "bottom-right",
                });
            });
        },

        async downloadPDF() {
            let requestBody = {
                'operations': this.shownOperationIds(),
                'graphs': await this.getGraphData(),
                'report-sections': this.activeReportSections,
                'header-logo': this.logoFilename
            };
            this.$api.post('/api/v2/plugins/debrief/pdf', requestBody, true).then((data) => {
                data = data.data;
                let dataStr = URL.createObjectURL(new Blob([data["pdf_bytes"]], { type: "application/pdf" }));
                let downloadAnchorNode = document.createElement("a");
                downloadAnchorNode.setAttribute("href", dataStr);
                downloadAnchorNode.setAttribute("download", data.filename);
                document.body.appendChild(downloadAnchorNode);
                downloadAnchorNode.click();
                downloadAnchorNode.remove();
            }).catch((error) => {
                console.error(error);
                toast({
                  message:
                  "Error downloading PDF report",
                  type: "is-danger",
                  dismissible: true,
                  pauseOnHover: true,
                  duration: 2000,
                  position: "bottom-right",
                });
            });
        },

        downloadJSON() {
          this.$api.post('/api/v2/plugins/debrief/json', { 'operations': this.shownOperationIds() }).then((data) => {
                data = data.data;
                this.downloadJson(data.filename, data);
            }).catch((error) => {
                console.error(error);
                toast({
                  message:
                  "Error downloading JSON report",
                  type: "is-danger",
                  dismissible: true,
                  pauseOnHover: true,
                  duration: 2000,
                  position: "bottom-right",
                });
            });
        },

         downloadJson(filename, data) {
            let dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(data, null, 2));
            let downloadAnchorNode = document.createElement('a');
            downloadAnchorNode.setAttribute("href", dataStr);
            downloadAnchorNode.setAttribute("download", filename + ".json");
            document.body.appendChild(downloadAnchorNode);
            downloadAnchorNode.click();
            downloadAnchorNode.remove();
        },

        async getGraphData() {
            let encodedGraphs = {}

            // Capture the topology SVG as the main graph for PDF
            const topoSvg = document.querySelector('.topo-svg');
            if (topoSvg) {
                // First ensure all hosts are revealed for the PDF snapshot
                const wasRevealed = new Set(this.topoRevealedHosts);
                if (this.topoData) {
                    const allHosts = new Set(Object.keys(this.topoData.hosts || {}));
                    allHosts.add('c2');
                    this.topoRevealedHosts = allHosts;
                }
                this.topoIsForReport = true;

                // Wait for Vue to re-render with all hosts/edges revealed
                await this.$nextTick();

                let newSvg = topoSvg.cloneNode(true);
                newSvg.setAttribute('id', 'copy-svg');

                // Make all elements visible in the clone
                newSvg.querySelectorAll('[style*="display: none"]').forEach((el) => {
                    el.style.display = '';
                });

                // The letters have the size for which the map was laid out
                newSvg.querySelectorAll('text').forEach((el) => el.setAttribute('font-size', MAP.letter));

                document.getElementById('copy').appendChild(newSvg);

                var bbox = newSvg.getBBox();
                var viewBox = [bbox.x - 10, bbox.y - 10, bbox.width + 20, bbox.height + 20].join(' ');
                newSvg.setAttribute('viewBox', viewBox);

                // Fix text colors for PDF
                newSvg.querySelectorAll('.topo-zone-label').forEach((el) => {
                    el.style.fill = '#333';
                });
                newSvg.querySelectorAll('.topo-host-label').forEach((el) => {
                    el.style.fill = '#333';
                });
                newSvg.querySelectorAll('.topo-host-ip').forEach((el) => {
                    el.style.fill = '#666';
                });

                // A line that comes to a name goes on behind it
                const network = '#f1f1f4';
                newSvg.querySelectorAll('.topo-host').forEach((el, number) => {
                    el.querySelectorAll('.topo-host-label, .topo-host-ip').forEach((name) => {
                        const { x, y, width, height } = name.getBBox();
                        const paper = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
                        Object.entries({ x, y, width, height, fill: this.topoHosts[number].id === 'c2' ? '#fff' : network }).forEach((entry) => paper.setAttribute(...entry));
                        name.before(paper);
                    });
                });

                // Light circles with dark border for print
                newSvg.querySelectorAll('.topo-host-bg').forEach((el) => {
                    el.setAttribute('fill', '#e8eaf0');
                    el.setAttribute('stroke', '#555');
                    el.setAttribute('stroke-width', '2');
                });

                // Tag image icons with a safe icon key for the Python backend to inline
                const allowedIcons = new Set(['linux.svg', 'windows.svg', 'darwin.svg', 'cloud.svg', 'unknown.svg']);
                newSvg.querySelectorAll('.topo-host-icon').forEach((el) => {
                    const href = el.getAttribute('href') || '';
                    const iconName = (href.split('/').pop() || '').trim();
                    if (allowedIcons.has(iconName)) {
                        el.setAttribute('data-icon-key', iconName);
                    }
                });

                // Make zone bands visible on white background
                newSvg.querySelectorAll('.topo-zone').forEach((el) => {
                    el.setAttribute('stroke', '#888');
                    el.setAttribute('stroke-width', '1.5');
                    el.setAttribute('fill', network);
                });

                // Inject edge paths directly — v-if may not have rendered them due to Set reactivity
                let edgesGroup = newSvg.querySelector('.topo-edges');
                if (!edgesGroup) {
                    edgesGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g');
                    edgesGroup.setAttribute('class', 'topo-edges');
                    // Insert before hosts so edges render behind icons
                    const hostsGroup = newSvg.querySelector('.topo-hosts');
                    if (hostsGroup && hostsGroup.parentNode === newSvg) {
                        newSvg.insertBefore(edgesGroup, hostsGroup);
                    } else {
                        newSvg.appendChild(edgesGroup);
                    }
                }
                // Clear any existing edges (may be stale from v-if)
                edgesGroup.innerHTML = '';
                // Add all computed edges
                this.topoEdges.forEach((edge) => {
                    if (edge.path) {
                        const pathEl = document.createElementNS('http://www.w3.org/2000/svg', 'path');
                        pathEl.setAttribute('d', edge.path);
                        pathEl.setAttribute('fill', 'none');
                        pathEl.setAttribute('stroke', '#555');
                        pathEl.setAttribute('stroke-width', '2');
                        pathEl.setAttribute('stroke-dasharray', '6 4');
                        edgesGroup.appendChild(pathEl);
                    }
                });

                // Remove glow/beacon animations
                newSvg.querySelectorAll('.topo-glow, .topo-beacon-dot, .topo-pulse').forEach((el) => el.remove());

                let serializedSvg = new XMLSerializer().serializeToString(newSvg);
                let encodedData = window.btoa(unescape(encodeURIComponent(serializedSvg)));

                // Use 'attackpath' key so the existing PDF section picks it up
                encodedGraphs['attackpath'] = encodedData;

                document.getElementById('copy').innerHTML = '';

                // The map of the page as it was
                this.topoRevealedHosts = wasRevealed;
                this.topoIsForReport = false;
            }

            // D3 force-directed graphs (steps, tactic, technique) are omitted from
            // PDF — their random layouts produce poor print output. The corresponding
            // table sections already convey the same information in a readable format.

            return encodedGraphs;
        },

        toggleLabels() {
            if (this.graphOptionLabels) {
                document.querySelectorAll('#debrief-graph .label').forEach((el) => el.style.display = '');
            } else {
                document.querySelectorAll('#debrief-graph .label').forEach((el) => el.style.display = 'none');
            }
        },

        toggleIcons() {
            if (this.graphOptionIcons) {
                document.querySelectorAll('#debrief-graph .svg-icon:not(.hidden)').forEach((el) => el.style.display = '');
            } else {
                document.querySelectorAll('#debrief-graph .svg-icon:not(.hidden)').forEach((el) => el.style.display = 'none');
            }
        },

        toggleSteps() {
            if (this.graphOptionSteps) {
                document.querySelectorAll('#debrief-graph .link').forEach((el) => el.style.display = '');
                document.querySelectorAll('#debrief-steps-svg .next_link').forEach((el) => el.style.display = '');
            } else {
                document.querySelectorAll('#debrief-graph .link').forEach((el) => el.style.display = 'none');
                document.querySelectorAll('#debrief-steps-svg .next_link').forEach((el) => el.style.display = 'none');
            }
        },

        toggleTactics() {
            let showing = [];
            document.querySelectorAll('#debrief-graph .link .icons').forEach((el) => {
                Array.from(el.children).forEach((child) => {
                    if (child.classList.contains('svg-icon') && !child.classList.contains('hidden')) showing.push(child);
                });
            });
            let hidden = [];
            document.querySelectorAll('#debrief-graph .link .icons').forEach((el) => {
                Array.from(el.children).forEach((child) => {
                    if (child.classList.contains('hidden')) hidden.push(child);
                });
            });

            showing.forEach((child) => {
                child.style.display = 'none';
                child.classList.add('hidden');
            });
            hidden.forEach((child) => {
                child.style.display = '';
                child.classList.remove('hidden');
            });
        },

        // Graph functions

        getNodesOrderedByTime() {
            function compareTimestamp(a, b) {
                if (Date.parse(a.dataset.timestamp) < Date.parse(b.dataset.timestamp)) {
                    return -1;
                }
                if (Date.parse(a.dataset.timestamp) > Date.parse(b.dataset.timestamp)) {
                    return 1;
                }
                return 0;
            }
            function getSortedNodes(id) {
                return Array.from(document.querySelectorAll(`#${id} .node`)).sort(compareTimestamp);
            }

            this.nodesOrderedByTime = {};
            this.nodesOrderedByTime["debrief-steps-svg"] = getSortedNodes("debrief-steps-svg");
            this.nodesOrderedByTime["debrief-attackpath-svg"] = getSortedNodes("debrief-attackpath-svg");
            this.nodesOrderedByTime["debrief-tactic-svg"] = getSortedNodes("debrief-tactic-svg");
            this.nodesOrderedByTime["debrief-technique-svg"] = getSortedNodes("debrief-technique-svg");
        },

        async visualizePlayPause() {
            this.getNodesOrderedByTime();
            this.isGraphPlaying = !this.isGraphPlaying;
            let id = `debrief-${this.selectedGraphType}-svg`;

            if (this.isGraphPlaying) {
                if (!this.nodesOrderedByTime[id].find(node => node.style.display == "none")) {
                    this.visualizeBeginning();
                }

                while (this.isGraphPlaying) {
                    await this.sleep(1000);
                    if (this.isGraphPlaying) {
                        this.visualizeStepForward();
                    }
                }
            }
        },

       sleep(ms) {
          return new Promise((resolve) => setTimeout(resolve, ms));
      },
        visualizeBeginning() {
            let id = `debrief-${this.selectedGraphType}-svg`;
            document.querySelectorAll(`#${id} .node:not(.c2)`).forEach((node) => node.style.display = 'none');
            document.querySelectorAll(`#${id} polyline`).forEach((node) => node.style.display = 'none');
        },

        visualizeEnd() {
            let id = `debrief-${this.selectedGraphType}-svg`;
            document.querySelectorAll(`#${id} .node`).forEach((node) => node.style.display = 'block');
            document.querySelectorAll(`#${id} polyline`).forEach((node) => node.style.display = 'block');
        },

        visualizeStepForward() {
            this.getNodesOrderedByTime();
            let id = `debrief-${this.selectedGraphType}-svg`;

            let nextNode = this.nodesOrderedByTime[id].find(node => node.style.display == "none");
            if (nextNode) {
                nextNode.style.display = 'block';

                let showingNodesIds = this.nodesOrderedByTime[id].filter(node => node.style.display !== "none").map(node => node.id);
                document.querySelectorAll(`#${id} polyline`).forEach((line) => {
                    if (showingNodesIds.includes(`node-${line.getAttribute('data-target')}`) && showingNodesIds.includes(`node-${line.getAttribute('data-source')}`)) {
                        line.style.display = "block";
                    }
                })
            }

            if (!this.nodesOrderedByTime[id].find(node => node.style.display == "none")) {
                this.isGraphPlaying = false;
            }
        },

        visualizeStepBack() {
            this.getNodesOrderedByTime();
            let id = `debrief-${this.selectedGraphType}-svg`;

            let prevNode = this.nodesOrderedByTime[id].slice().reverse().find(node => node.style.display != "none");

            if (prevNode.id !== "node-0") {
                prevNode.style.display = 'none';

                let showingNodesIds = this.nodesOrderedByTime[id].filter(node => node.style.display != "none").map(node => node.id);
                document.querySelectorAll(`#${id} polyline`).forEach((line) => {
                    if (!showingNodesIds.includes(`node-${line.getAttribute('data-target')}`) || !showingNodesIds.includes(`node-${line.getAttribute('data-source')}`)) {
                        line.style.display = 'none';
                    }
                });
            }
        },
        useCustomLogoChange () {
            this.logoUpload = null;
            if (!this.useCustomLogo) this.logoFilename = '';
        },

        // ==================== REPLAY METHODS ====================

        initReplay() {
            this.replayPause();
            this.replayCursor = -1;
            this.replayExpandedIdx = -1;
            this.topoSelectedHost = null;
            this.topoActiveHost = null;
            this.topoNewestEdge = -1;

            this.topoCommandEdges = new Set();
            this.topoCommandDotT = {};
            this.topoStepCounts = {};
            this.topoShowAll = false;
            // Reset to C2 only — progressive reveal starts from here
            this.topoRevealedHosts = new Set(['c2']);
            this.topoVisitedHosts = new Set();
        },

        async replayPlay() {
            if (!this.replaySteps.length) return;
            if (this.replayCursor >= this.replaySteps.length - 1) {
                // Restart from beginning
                this.replayCursor = -1;
                this.topoRevealedHosts = new Set(['c2']);
                this.topoVisitedHosts = new Set();
                this.topoActiveHost = null;
                this.topoNewestEdge = -1;

                this.topoCommandEdges = new Set();
                this.topoCommandDotT = {};
                this.topoStepCounts = {};
            }
            this.replayPlaying = true;
            while (this.replayPlaying && this.replayCursor < this.replaySteps.length - 1) {
                this.replayCursor++;
                const prevRevealed = new Set(this.topoRevealedHosts);
                this.replayUpdateTopo();
                const seq = this.topoData.replay_sequence || [];
                const item = seq[this.replayCursor];
                const paw = item ? item.paw : null;
                const isNewHost = paw && !prevRevealed.has(paw);
                const step = item ? (item.step || {}) : {};
                const stepStatus = step.status != null ? step.status : 0;

                if (isNewHost && this.replayPlaying) {
                    // New host: show edge appearing, brief pause, then beacon back
                    await this.sleep(200);
                    if (this.replayPlaying) {
                        await this.replayBeaconToC2(paw, stepStatus);
                    }
                } else if (paw && this.replayPlaying) {
                    // Existing host: animate C2 sending command, then host beaconing result
                    await this.replayCommandToHost(paw);
                    if (this.replayPlaying) {
                        await this.sleep(80);
                        await this.replayBeaconToC2(paw, stepStatus);
                    }
                }
                // Wait between steps
                if (this.replayPlaying) {
                    await this.sleep(this.replaySpeed);
                }
            }
            this.replayPlaying = false;
        },

        replayPause() {
            this.replayPlaying = false;
        },

        replayStepForward() {
            if (this.replayCursor < this.replaySteps.length - 1) {
                this.replayCursor++;
                this.replayUpdateTopo();
            }
        },

        replayStepBack() {
            // Can't easily undo progressive reveal, just go back one cursor
            if (this.replayCursor > 0) {
                this.replayCursor--;
            }
        },

        replayJumpToStart() {
            this.replayPause();
            this.replayCursor = -1;
            this.topoRevealedHosts = new Set(['c2']);
            this.topoVisitedHosts = new Set();
            this.topoActiveHost = null;
            this.topoNewestEdge = -1;

            this.topoCommandEdges = new Set();
            this.topoCommandDotT = {};
            this.topoStepCounts = {};
        },

        replayJumpToEnd() {
            this.replayPause();
            this.topoRevealAll();
            this.replayCursor = this.replaySteps.length - 1;
        },

        topoRevealAll() {
            if (!this.topoData) return;
            const allHosts = new Set(Object.keys(this.topoData.hosts || {}));
            allHosts.add('c2');
            this.topoRevealedHosts = allHosts;
            this.topoVisitedHosts = new Set(allHosts);
            this.topoActiveHost = null;
            this.topoNewestEdge = -1;

            this.topoCommandEdges = new Set();
            this.topoCommandDotT = {};
            this.topoStepCounts = {};
            for (const [paw, steps] of Object.entries(this.topoData.steps_by_host || {})) {
                this.topoStepCounts[paw] = steps.length;
            }
            this.topoShowAll = true;
        },

        replayMarkerPct(idx) {
            if (this.replaySteps.length <= 1) return 50;
            return (idx / (this.replaySteps.length - 1)) * 100;
        },

        replayMarkerClass(idx) {
            return {
                'is-active': idx === this.replayCursor,
                'is-past': idx < this.replayCursor,
                'is-future': idx > this.replayCursor,
            };
        },

        replayDotClass(status) {
            return {
                'is-success': status === 0,
                'is-danger': status === 1,
                'is-info': status === 124,
                'is-dark': status === -2,
                'is-warning': status === -3,
                'is-light': status === -4,
            };
        },

        replayStatusTagClass(status) {
            if (status === 0) return 'is-success';
            if (status === 1) return 'is-danger';
            if (status === 124) return 'is-info';
            if (status === -2) return 'is-dark';
            if (status === -3) return 'is-warning';
            if (status === -4) return 'is-light';
            if (status === -5) return 'is-link';
            return 'is-dark';
        },

        replayPlatformIcon(step) {
            // Find the agent's platform from loaded agents
            const agent = this.agents.find(a => a.paw === step.paw);
            if (agent) {
                if (agent.platform === 'windows') return 'fab fa-windows';
                if (agent.platform === 'linux') return 'fab fa-linux';
                if (agent.platform === 'darwin') return 'fab fa-apple';
            }
            return 'fas fa-desktop';
        },

        replayDecodeCommand(step) {
            try {
                return b64DecodeUnicode(step.command);
            } catch {
                return step.command || 'N/A';
            }
        },

        // ==================== TOPOLOGY METHODS ====================

        replayUpdateTopo() {
            if (!this.topoData || this.replayCursor < 0) return;
            const seq = this.topoData.replay_sequence || [];
            const item = seq[this.replayCursor];
            if (!item) return;

            const paw = item.paw;
            const wasRevealed = this.topoRevealedHosts.has(paw);

            // Reveal this host
            this.topoRevealedHosts = new Set(this.topoRevealedHosts);
            this.topoRevealedHosts.add(paw);
            this.topoActiveHost = paw;
            this.topoVisitedHosts = new Set(this.topoVisitedHosts);
            this.topoVisitedHosts.add(paw);

            // Update step count for this host
            this.topoStepCounts = { ...this.topoStepCounts };
            this.topoStepCounts[paw] = (this.topoStepCounts[paw] || 0) + 1;

            // If this is a newly revealed host, show the edge + batch-reveal discovered hosts
            this.topoNewestEdge = -1;

            this.topoCommandEdges = new Set();
            this.topoCommandDotT = {};
            if (!wasRevealed) {
                const edgeIdx = this.topoEdges.findIndex(e => e.target === paw);
                if (edgeIdx >= 0) {
                    this.topoRevealedHosts.add(this.topoEdges[edgeIdx].source);
                    this.topoNewestEdge = edgeIdx;
                }
                // Batch-reveal all discovered hosts visible to ANY revealed agent:
                // 1. In any subnet that a revealed agent has access to
                // 2. Any host whose discovered_by includes a revealed agent's paw
                if (this.topoData) {
                    // Collect all subnets accessible by all revealed compromised hosts
                    const allRevealedSubnets = new Set();
                    for (const revPaw of this.topoRevealedHosts) {
                        const rHost = (this.topoData.hosts || {})[revPaw];
                        if (!rHost || !rHost.compromised) continue;
                        for (const ip of (rHost.ips || [])) {
                            const p = ip.split('.');
                            if (p.length === 4) allRevealedSubnets.add(`${p[0]}.${p[1]}.${p[2]}.0/24`);
                        }
                    }

                    for (const [hid, host] of Object.entries(this.topoData.hosts || {})) {
                        if (host.compromised || this.topoRevealedHosts.has(hid)) continue;
                        // Check if discovered by any revealed agent
                        const discoveredByRevealed = (host.discovered_by || []).some(
                            p => this.topoRevealedHosts.has(p)
                        );
                        // Check if in a subnet accessible by any revealed agent
                        let inAccessibleSubnet = false;
                        for (const ip of (host.ips || [])) {
                            const p = ip.split('.');
                            const cidr = p.length === 4 ? `${p[0]}.${p[1]}.${p[2]}.0/24` : null;
                            if (cidr && allRevealedSubnets.has(cidr)) { inAccessibleSubnet = true; break; }
                        }
                        if (discoveredByRevealed || inAccessibleSubnet) {
                            this.topoRevealedHosts.add(hid);
                        }
                    }
                }
            }
        },

        // Compute position of beacon dot along an edge (target→source direction: host back to C2)
        topoBeaconDotPos(edgeIdx) {
            const t = this.topoBeaconDotT[edgeIdx] || 0;
            const edge = this.topoEdges[edgeIdx];
            if (!edge) return { x: 0, y: 0 };
            const hostMap = {};
            this.topoHosts.forEach(h => { hostMap[h.id] = h; });
            const src = hostMap[edge.source];
            const tgt = hostMap[edge.target];
            if (!src || !tgt) return { x: 0, y: 0 };
            // t=0 is target (host), t=1 is source (C2 direction)
            return {
                x: tgt.x + (src.x - tgt.x) * t,
                y: tgt.y + (src.y - tgt.y) * t,
            };
        },

        // Compute position of command dot along an edge (source→target direction: C2 to host)
        topoCommandDotPos(edgeIdx) {
            const t = this.topoCommandDotT[edgeIdx] || 0;
            const edge = this.topoEdges[edgeIdx];
            if (!edge) return { x: 0, y: 0 };
            const hostMap = {};
            this.topoHosts.forEach(h => { hostMap[h.id] = h; });
            const src = hostMap[edge.source];
            const tgt = hostMap[edge.target];
            if (!src || !tgt) return { x: 0, y: 0 };
            // t=0 is source (C2), t=1 is target (host)
            return {
                x: src.x + (tgt.x - src.x) * t,
                y: src.y + (tgt.y - src.y) * t,
            };
        },

        // Animate command dot from C2 to host along the path
        async replayCommandToHost(paw) {
            if (!this.topoData || !this.topoData.path_to_c2) return;
            const pathHosts = this.topoData.path_to_c2[paw];
            if (!pathHosts || pathHosts.length < 2) return;

            // path_to_c2 is [host, ..., c2], so reverse for C2→host direction
            const reversed = [...pathHosts].reverse();
            for (let i = 0; i < reversed.length - 1; i++) {
                if (!this.replayPlaying && i > 0) break;
                const from = reversed[i];
                const to = reversed[i + 1];

                const edgeIdx = this.topoEdges.findIndex(e =>
                    (e.source === from && e.target === to) || (e.source === to && e.target === from)
                );
                if (edgeIdx < 0) continue;

                this.topoCommandEdges = new Set(this.topoCommandEdges);
                this.topoCommandEdges.add(edgeIdx);
                this.topoCommandDotT = { ...this.topoCommandDotT, [edgeIdx]: 0 };

                const steps = 8;
                for (let s = 0; s <= steps; s++) {
                    this.topoCommandDotT = { ...this.topoCommandDotT, [edgeIdx]: s / steps };
                    await this.sleep(20);
                }

                this.topoCommandEdges = new Set(this.topoCommandEdges);
                this.topoCommandEdges.delete(edgeIdx);
            }
        },

        // Animate beacon dot from host back to C2, colored by status
        async replayBeaconToC2(paw, status) {
            if (!this.topoData || !this.topoData.path_to_c2) return;
            const pathHosts = this.topoData.path_to_c2[paw];
            if (!pathHosts || pathHosts.length < 2) return;

            // Set beacon color based on step status (0 = success, 1 = failure)
            this.topoBeaconDotColor = (status === 0 || status === -3) ? '#44AA99' : '#CC3311';

            for (let i = 0; i < pathHosts.length - 1; i++) {
                if (!this.replayPlaying && i > 0) break;
                const from = pathHosts[i];
                const to = pathHosts[i + 1];

                const edgeIdx = this.topoEdges.findIndex(e =>
                    (e.source === to && e.target === from) || (e.source === from && e.target === to)
                );
                if (edgeIdx < 0) continue;

                this.topoBeaconEdges = new Set(this.topoBeaconEdges);
                this.topoBeaconEdges.add(edgeIdx);
                this.topoBeaconDotT = { ...this.topoBeaconDotT, [edgeIdx]: 0 };

                const steps = 8;
                for (let s = 0; s <= steps; s++) {
                    this.topoBeaconDotT = { ...this.topoBeaconDotT, [edgeIdx]: s / steps };
                    await this.sleep(20);
                }

                this.topoBeaconEdges = new Set(this.topoBeaconEdges);
                this.topoBeaconEdges.delete(edgeIdx);
            }
        },

        // How much room a text takes on the map
        topoTextWidth(text) {
            this._pen ??= document.createElement('canvas').getContext('2d');
            this._pen.font = `500 ${MAP.letter}px ${getComputedStyle(document.body).fontFamily}`;
            return Math.ceil(this._pen.measureText(text).width); // whole, so that a text fits into the room that was made for it
        },

        // The text, or as much of it as fits and three dots
        topoFit(text, room) {
            if (this.topoTextWidth(text) <= room) return text;
            let end = text.length;
            while (end > 1 && this.topoTextWidth(`${text.slice(0, end)}…`) > room) end--;
            return `${text.slice(0, end)}…`;
        },

        // The address of a host, if its name is not the address already
        topoAddress(host) {
            const ip = (host.ips || [])[0];
            return ip && ip !== host.hostname ? `(${ip})` : '';
        },

        // Moves the map in its box as little as needed to see this host. The server, with which all begins, comes into the middle.
        async topoShow(id) {
            await this.$nextTick();
            const box = this.$refs.topoMainCanvas, map = box?.querySelector('.topo-svg');
            const host = this.topoHosts.find((h) => h.id === id);
            if (!map || !host) return;
            const scale = map.getBoundingClientRect().width / this.topoSvgWidth;
            const move = (at, room, size, start) => Math.min(Math.max(start, at + room - size), at - room);
            const top = id === 'c2' ? host.y * scale - box.clientHeight / 2 : box.scrollTop;
            box.scrollTop = move(host.y * scale, (this.topoIconRadius + MAP.below) * scale, box.clientHeight, top);
            box.scrollLeft = move((host.left + host.width / 2) * scale, (host.width + MAP.gap) / 2 * scale, box.clientWidth, box.scrollLeft);
        },

        topoSelectHost(host) {
            this.topoSelectedHost = host.compromised ? this.topoData.hosts[host.id] : host;
            this.topoShow(host.id); // the panel takes room from the map
        },

        topoHostCurrentSteps(hostId) {
            return this.topoStepCounts[hostId] || 0;
        },

        topoSubnetRevealed(subnet) {
            return subnet.hosts.some(hid => this.topoRevealedHosts.has(hid));
        },

        topoSubnetVisible(subnet) {
            // Show if it has a revealed host
            if (subnet.hosts.some(hid => this.topoRevealedHosts.has(hid))) return true;
            // Show empty subnets only when an agent that can see that network is revealed
            if (subnet.hosts.length === 0 && this.topoData) {
                // Check if any revealed agent has an IP in this subnet
                for (const [hid, host] of Object.entries(this.topoData.hosts || {})) {
                    if (!this.topoRevealedHosts.has(hid)) continue;
                    for (const ip of (host.ips || [])) {
                        const parts = ip.split('.');
                        if (parts.length === 4) {
                            const cidr = `${parts[0]}.${parts[1]}.${parts[2]}.0/24`;
                            if (cidr === subnet.cidr) return true;
                        }
                    }
                }
            }
            return false;
        },

        topoPlatformSvg(platform) {
            const map = {
                linux: '/debrief/img/linux.svg',
                windows: '/debrief/img/windows.svg',
                darwin: '/debrief/img/darwin.svg',
                server: '/debrief/img/cloud.svg',
            };
            return map[platform] || '/debrief/img/unknown.svg';
        },

        topoZoneColor(index) {
            const colors = [
                'rgba(117, 11, 32, 0.10)',
                'rgba(30, 30, 100, 0.12)',
                'rgba(30, 100, 30, 0.10)',
                'rgba(100, 80, 20, 0.10)',
                'rgba(60, 60, 60, 0.12)',
            ];
            return colors[index % colors.length];
        },
  },
  computed: {
        // Where the networks and the hosts stand. Nothing lies on anything else. `left` and `width` are the room of a host with its name.
        topoLayout() {
            const hosts = this.topoData?.hosts || {};
            const radius = this.topoIconRadius;
            const hostHeight = 2 * radius + MAP.below;
            const nameWidth = (host) => Math.max(this.topoTextWidth(host.hostname), this.topoTextWidth(this.topoAddress(host)));
            const bounded = (width) => Math.min(Math.max(width + 2 * MAP.gap, MAP.least), this.topoIsForReport ? Infinity : MAP.most);
            const placed = {};
            const c2Width = hosts.c2 ? bounded(nameWidth(hosts.c2)) : MAP.least;
            let x = c2Width + MAP.margin;
            const subnets = (this.topoData?.subnets || []).map((subnet) => {
                const known = subnet.hosts.filter((id) => hosts[id]);
                const compromised = known.filter((id) => hosts[id].compromised);
                const discovered = known.filter((id) => !hosts[id].compromised);
                const small = discovered.length > MAP.many ? discovered : [];
                const large = small.length ? compromised : [...compromised, ...discovered];
                const beside = 3 * MAP.dot;
                const w = bounded(Math.max(0, ...large.map((id) => nameWidth(hosts[id])), ...small.map((id) => beside + this.topoTextWidth(hosts[id].hostname))));
                let y = MAP.margin + MAP.head;
                large.forEach((id) => {
                    placed[id] = { x: x + w / 2, y: y + MAP.gap + radius, left: x, width: w, room: w - MAP.gap, radius, isSmall: false };
                    y += hostHeight;
                });
                small.forEach((id) => {
                    placed[id] = { x: x + MAP.gap + MAP.dot, y: y + MAP.row / 2, left: x, width: w, room: w - 2 * MAP.gap - beside, radius: MAP.dot, isSmall: true };
                    y += MAP.row;
                });
                const h = Math.max(y + MAP.gap - MAP.margin, known.length ? 0 : 80);
                const band = { cidr: subnet.cidr, x, y: MAP.margin, w, h, hosts: subnet.hosts };
                x += w + MAP.gap;
                return band;
            });
            const height = Math.max(300, ...subnets.map((subnet) => subnet.y + subnet.h + MAP.margin));
            placed.c2 = { x: c2Width / 2, y: height / 2, left: 0, width: c2Width, room: c2Width - MAP.gap, radius, isSmall: false };
            return { subnets, placed, width: Math.max(640, x + MAP.margin), height };
        },

        topoSubnets() {
            return this.topoLayout.subnets;
        },

        topoHosts() {
            const { placed } = this.topoLayout;
            return Object.entries(this.topoData?.hosts || {}).map(([id, host]) => {
                const place = placed[id] || placed.c2;
                const address = this.topoAddress(host);
                return {
                    ...host, ...place, isPivot: host.is_pivot || false,
                    shownName: this.topoFit(host.hostname, place.room), address, shownAddress: this.topoFit(address, place.room),
                };
            });
        },

        topoEdges() {
            if (!this.topoData) return [];
            const edges = this.topoData.edges || [];
            const hostMap = {};
            this.topoHosts.forEach(h => { hostMap[h.id] = h; });
            return edges.map(e => {
                const src = hostMap[e.source];
                const tgt = hostMap[e.target];
                if (!src || !tgt) return { ...e, path: '', reversePath: '' };
                const mx = (src.x + tgt.x) / 2;
                const my = (src.y + tgt.y) / 2;
                const dx = tgt.x - src.x;
                const curveOffset = Math.min(Math.abs(dx) * 0.2, 30);
                const path = `M ${src.x} ${src.y} Q ${mx + curveOffset} ${my} ${tgt.x} ${tgt.y}`;
                // Reverse path for beacon traveling back to C2
                const reversePath = `M ${tgt.x} ${tgt.y} Q ${mx + curveOffset} ${my} ${src.x} ${src.y}`;
                return { ...e, path, reversePath };
            });
        },

        topoViewBox() {
            const w = this.topoSvgWidth;
            const h = this.topoSvgHeight;
            return `0 0 ${w} ${h}`;
        },

        // Dynamic icon scale — clamp between 24 and 44 based on host and subnet count
        topoIconRadius() {
            if (!this.topoData) return 36;
            const hostCount = Object.keys(this.topoData.hosts || {}).length;
            const subnetCount = (this.topoData.subnets || []).length;
            // Scale: 44 for ≤4 hosts, smoothly down to 24 for 20+ hosts
            const byHosts = Math.max(24, Math.min(44, Math.round(52 - hostCount * 1.4)));
            // Cap for few subnets so a single subnet doesn't produce giant icons
            const bySubnets = Math.max(28, Math.min(44, 20 + subnetCount * 8));
            return Math.min(byHosts, bySubnets);
        },

        topoSvgWidth() {
            return this.topoLayout.width;
        },

        topoSvgHeight() {
            return this.topoLayout.height;
        },

        otherOperations() {
            return this.operations.filter(({ id }) => this.otherOperationIds.includes(id));
        },

        moreOperations() {
            return this.operations.filter(({ id }) => !this.shownOperationIds().includes(id));
        },

        // For each operation its tactics in the order of the steps, each time with the techniques
        tacticOrders() {
            return this.stats.map(({ id, name, chain }) => {
                const order = [];
                chain.filter(({ cleanup }) => !cleanup).forEach(({ ability }) => {
                    if (order.at(-1)?.tactic !== ability.tactic) order.push({ tactic: ability.tactic, techniques: new Set() });
                    order.at(-1).techniques.add(ability.technique_name);
                });
                return { id, name, order };
            });
        },

        topoOperationName() {
            return [...this.operations.filter(({ id }) => id === this.selectedOperationId), ...this.otherOperations].map(({ name }) => name).join(', ');
        },

        topoHostSteps() {
            if (!this.topoSelectedHost || !this.topoData) return [];
            const paw = this.topoSelectedHost.agent_paw || this.topoSelectedHost.id;
            return (this.topoData.steps_by_host || {})[paw] || [];
        },

        replaySteps() {
            // Use topology replay_sequence if available (preferred — has correct ordering)
            if (this.topoData && this.topoData.replay_sequence && this.topoData.replay_sequence.length) {
                return this.topoData.replay_sequence;
            }
            // Fallback to operation steps
            if (!this.steps || !this.steps.length) return [];
            return [...this.steps].sort((a, b) => {
                const ta = a.finish || a.decide || '';
                const tb = b.finish || b.decide || '';
                return ta.localeCompare(tb);
            });
        },

        replayProgressPct() {
            if (this.replaySteps.length <= 1) return this.replayCursor >= 0 ? 100 : 0;
            if (this.replayCursor < 0) return 0;
            return (this.replayCursor / (this.replaySteps.length - 1)) * 100;
        },
  },
};
</script>

<template lang="pug">
div
  h2 Debrief
  p
    strong Campaign Analytics.
    |  Debrief gathers overall campaign information and analytics for one or several operations.
    |  It provides a centralized view of operation metadata, a map of the network with a replay,
    |  the steps, the techniques and tactics used, and the facts discovered by the operations.

hr

div
  .buttons
    button.button.is-primary.is-small(:disabled="!selectedOperationId.length", @click="showReportModal = true")
      span.icon.is-small
        font-awesome-icon(icon="fas fa-download")
      span Download PDF Report
    button.button.is-primary.is-small(:disabled="!selectedOperationId.length", @click="downloadJSON")
      span.icon.is-small
        font-awesome-icon(icon="fas fa-download")
      span Download Operation JSON

  //- Hidden elements needed for PDF graph export
  #images(style="display: none")
  #copy
  #debrief-graph(style="display:none")
    .d3-tooltip#op-tooltip(style="opacity: 0")
    svg#debrief-steps-svg.op-svg.debrief-svg
    svg#debrief-attackpath-svg.op-svg.debrief-svg
    svg#debrief-tactic-svg.op-svg.debrief-svg
    svg#debrief-technique-svg.op-svg.debrief-svg

  .debrief-choice.mb-3
    .select.is-small
      select(v-model="selectedOperationId", aria-label="Operation", @change="otherOperationIds = []; loadOperation()")
        option(disabled selected value="") Select an operation
        template(v-for="operation in operations", :key="operation.id")
          option(:value="operation.id") {{ operation.name }}
    template(v-if="selectedOperationId.length")
      span.tag(v-for="operation in otherOperations", :key="operation.id")
        | {{ operation.name }}
        button.delete.is-small(type="button", :aria-label="`Take out ${operation.name}`", @click="takeOutOperation(operation.id)")
      .select.is-small(v-if="moreOperations.length")
        select(aria-label="Add an operation", @change="addOperation")
          option(disabled selected value="") Add an operation
          option(v-for="operation in moreOperations", :key="operation.id", :value="operation.id") {{ operation.name }}

  //- TOPOLOGY VIEW — full width
  .topo-main-canvas(v-show="selectedOperationId.length")
        //- Operation title
        .has-text-centered.mb-2(v-if="selectedOperationId.length")
          strong.has-text-grey.debrief-names {{ topoOperationName }}

        //- Replay controls (integrated here, not in a separate tab)
        .topo-controls.mb-2
          .buttons.has-addons.is-centered.mb-0
            button.button.is-small.is-dark(@click="replayJumpToStart", :disabled="!replaySteps.length")
              span.icon
                font-awesome-icon(icon="fas fa-fast-backward")
            button.button.is-small.is-dark(@click="replayStepBack", :disabled="!replaySteps.length")
              span.icon
                font-awesome-icon(icon="fas fa-backward")
            button.button.is-small.is-dark(v-if="!replayPlaying", @click="replayPlay", :disabled="!replaySteps.length")
              span.icon
                font-awesome-icon(icon="fas fa-play")
            button.button.is-small.is-dark(v-else, @click="replayPause")
              span.icon
                font-awesome-icon(icon="fas fa-pause")
            button.button.is-small.is-dark(@click="replayStepForward", :disabled="!replaySteps.length")
              span.icon
                font-awesome-icon(icon="fas fa-forward")
            button.button.is-small.is-dark(@click="replayJumpToEnd", :disabled="!replaySteps.length")
              span.icon
                font-awesome-icon(icon="fas fa-fast-forward")
          .has-text-centered.mt-1
            span.is-size-7.has-text-grey Step {{ Math.max(replayCursor + 1, 0) }} / {{ replaySteps.length }}

        //- Legend (outside canvas)
        .topo-legend-row(v-if="topoData")
          span.topo-legend-item
            span.topo-legend-dot(style="border: 2px solid #cc3311")
            span Path
          span.topo-legend-item
            span.topo-legend-dot(style="border: 2px dashed #FFB000")
            span Pivot
          span.topo-legend-item
            span.topo-legend-dot(style="background:#6688cc")
            span Command
          span.topo-legend-item
            span.topo-legend-dot(style="background:#44AA99")
            span Success
          span.topo-legend-item
            span.topo-legend-dot(style="background:#CC3311")
            span Failure
          span.topo-legend-item
            span.topo-legend-dot.topo-legend-found ?
            span Discovered

        //- Topology canvas + slide-out
        .topo-split
          .topo-canvas(ref="topoMainCanvas")
            svg.topo-svg(
              v-if="topoData",
              :viewBox="topoViewBox",
              :style="{ '--map-width': `${topoSvgWidth}px`, '--map-shape': topoSvgWidth / topoSvgHeight }",
              preserveAspectRatio="xMidYMid meet",
              xmlns="http://www.w3.org/2000/svg"
            )
              //- Subnet zone bands — only show when a host in the subnet is revealed
              //- Empty subnets (networks seen but no agents) appear when their parent agent is revealed
              g.topo-subnets
                template(v-for="(subnet, si) in topoSubnets", :key="si")
                  template(v-if="topoSubnetVisible(subnet)")
                    rect.topo-zone(
                      :x="subnet.x", :y="subnet.y",
                      :width="subnet.w", :height="subnet.h",
                      :fill="topoZoneColor(si)", rx="6"
                    )
                    text.topo-zone-label(:x="subnet.x + subnet.w / 2", :y="subnet.y + 18", text-anchor="middle") {{ subnet.cidr }}
              //- Edges
              g.topo-edges
                template(v-for="(edge, ei) in topoEdges", :key="ei")
                  template(v-if="topoRevealedHosts.has(edge.source) && topoRevealedHosts.has(edge.target)")
                    path.topo-edge(
                      :id="'topo-path-' + ei",
                      :d="edge.path",
                      :class="{ 'is-newest': topoNewestEdge === ei }",
                      fill="none"
                    )
                    //- Command dot — C2 sending instruction to host (forward along edge)
                    circle.topo-command-dot(
                      v-if="topoCommandEdges.has(ei)",
                      r="4", fill="#6688cc",
                      :cx="topoCommandDotPos(ei).x",
                      :cy="topoCommandDotPos(ei).y"
                    )
                    //- Beacon dot — host reporting back to C2 (reverse along edge), color = status
                    circle.topo-beacon-dot(
                      v-if="topoBeaconEdges.has(ei)",
                      r="4", :fill="topoBeaconDotColor",
                      :cx="topoBeaconDotPos(ei).x",
                      :cy="topoBeaconDotPos(ei).y"
                    )
                    //- Red pulse: edge appearing (first contact)
                    circle.topo-pulse(v-if="topoNewestEdge === ei", r="2", fill="#cc3311")
                      animateMotion(dur="0.5s", repeatCount="1", :path="edge.path")
              //- Host icons
              g.topo-hosts
                template(v-for="host in topoHosts", :key="host.id")
                  g.topo-host(
                    v-show="topoRevealedHosts.has(host.id)",
                    :transform="`translate(${host.x}, ${host.y})`",
                    :class="{ 'is-compromised': host.compromised, 'is-discovered': !host.compromised, 'is-active': topoActiveHost === host.id, 'is-visited': topoVisitedHosts.has(host.id) }",
                    v-tooltip="[host.hostname, (host.ips || []).join(', ') || 'No IP', host.platform].join(', ')",
                    role="button",
                    tabindex="0",
                    @click="topoSelectHost(host)",
                    @keydown.enter.prevent="topoSelectHost(host)",
                    @keydown.space.prevent="topoSelectHost(host)",
                    @keyup.tab="topoShow(host.id)"
                  )
                    circle.topo-glow(:r="host.radius + 6", v-if="topoActiveHost === host.id")
                    circle.topo-host-bg(:r="host.radius")
                    image.topo-host-icon(:href="topoPlatformSvg(host.platform)", :x="-0.65 * host.radius", :y="-0.65 * host.radius", :width="1.3 * host.radius", :height="1.3 * host.radius")
                    //- Pivot indicator: dashed orange ring
                    circle.topo-pivot-ring(v-if="host.isPivot", :r="host.radius + 4", fill="none", stroke="#FFB000", stroke-width="1.5", stroke-dasharray="4 3")
                    text.topo-host-label(v-if="host.isSmall", :x="2 * host.radius", y="5") {{ host.shownName }}
                    text.topo-host-label(v-else, :y="host.radius + 20", text-anchor="middle") {{ host.shownName }}
                    text.topo-host-ip(v-if="host.address && !host.isSmall", :y="host.radius + 36", text-anchor="middle", font-size="0.75em", fill="#aaa") {{ host.shownAddress }}
                    g.topo-badge(v-if="host.compromised && topoHostCurrentSteps(host.id) > 0")
                      circle(:cx="host.radius - 4", :cy="4 - host.radius", :r="topoHostCurrentSteps(host.id) > 99 ? 13 : 10", fill="#4c0089")
                      text(:x="host.radius - 4", :y="4 - host.radius", text-anchor="middle", dominant-baseline="central", fill="white", font-size="0.75em") {{ topoHostCurrentSteps(host.id) }}

              //- (beacon dots rendered per-edge above)

            .has-text-centered.py-4(v-if="!topoData && selectedOperationId.length")
              p.has-text-grey.is-size-7 Loading topology...

          //- (legend moved outside topo-split)

          //- Slide-out detail panel (click a host)
          .topo-detail(v-if="topoSelectedHost")
            .topo-detail-header
              .is-flex.is-align-items-center.is-justify-content-space-between
                strong {{ topoSelectedHost.hostname }}
                button.delete.is-small(@click="topoSelectedHost = null")
              p.is-size-7.has-text-grey {{ topoSelectedHost.ips.join(', ') }}
              .tags.mt-1
                span.tag.is-small(:class="topoSelectedHost.compromised ? 'is-danger' : 'is-dark'") {{ topoSelectedHost.compromised ? 'Compromised' : 'Discovered' }}
                span.tag.is-small(v-if="topoSelectedHost.platform !== 'unknown'") {{ topoSelectedHost.platform }}
                span.tag.is-small(v-if="topoSelectedHost.privilege") {{ topoSelectedHost.privilege }}
            .topo-detail-section(v-if="topoSelectedHost.compromised && topoHostSteps.length")
              p.is-size-7.has-text-weight-bold.mb-1 Steps ({{ topoHostSteps.length }})
              .topo-step(v-for="step in topoHostSteps", :key="step.id", v-pressable, @click="topoExpandedStep = (topoExpandedStep === step.id ? null : step.id)")
                .is-flex.is-align-items-center
                  span.topo-step-dot(:class="replayStatusTagClass(step.status)")
                  span.is-size-7.topo-step-name {{ step.ability_name }}
                  span.has-text-grey.topo-step-tactic {{ step.tactic }}
                .topo-step-detail(v-if="topoExpandedStep === step.id")
                  p.is-size-7.has-text-grey {{ step.technique_id }} {{ step.technique_name }}
                  pre.replay-pre(v-if="step.command") {{ replayDecodeCommand({ command: step.command }) }}
            .topo-detail-section(v-if="!topoSelectedHost.compromised && topoSelectedHost.intel && topoSelectedHost.intel.length")
              p.is-size-7.has-text-weight-bold.mb-1 Gathered Intel
              .topo-intel(v-for="item in topoSelectedHost.intel", :key="item.trait + item.value")
                span.is-size-7.has-text-grey {{ item.trait }}:
                span.is-size-7.ml-1 {{ item.value }}
            .topo-detail-section(v-if="!topoSelectedHost.compromised && (!topoSelectedHost.intel || !topoSelectedHost.intel.length)")
              p.is-size-7.has-text-grey No intel gathered

  .tabs.is-centered.debrief-tabs(v-show="selectedOperationId.length")
    ul.ml-0
      li(v-for="(name, tab) in { stats: 'Stats', agents: 'Agents', steps: 'Steps', tactics: 'TTPs', facts: 'Facts' }", :key="tab", v-pressable, :class="{ 'is-active': activeTab === tab }", :aria-pressed="activeTab === tab", @click="activeTab = tab")
        a
          span {{ name }}

  div.debrief-tab-content(v-show="selectedOperationId.length")
    //- STATS TABLE
    .table-container(v-show="activeTab === 'stats'")
      table.debrief-table
        thead
          tr
            th Name
            th State
            th Planner
            th Objective
            th Started
        tbody
          template(v-for="stat in stats", :key="stat.id")
            tr
              td.has-text-weight-bold {{ stat.name }}
              td
                span.tag.is-small(:class="stat.state === 'finished' ? 'is-success' : 'is-warning'") {{ stat.state.toUpperCase() }}
              td {{ stat.planner.name }}
              td {{ stat.objective.name }}
              td.has-text-grey.debrief-time {{ stat.start }}

    //- AGENTS TABLE
    .table-container(v-show="activeTab === 'agents'")
      table.debrief-table
        thead
          tr
            th
            th Paw
            th Host
            th Platform
            th Username
            th Privilege
            th Executable
        tbody
          template(v-for="agent in agents", :key="agent.paw")
            tr
              td
                img.debrief-platform(:src="topoPlatformSvg(agent.platform)", alt="")
              td.has-text-weight-bold {{ agent.paw }}
              td {{ agent.host }}
              td {{ agent.platform }}
              td {{ agent.username }}
              td
                span.tag.is-small(:class="agent.privilege === 'Elevated' ? 'is-danger' : 'is-dark'") {{ agent.privilege }}
              td.has-text-grey {{ agent.exe_name }}

    //- STEPS TABLE
    .table-container(v-show="activeTab === 'steps'")
      table.debrief-table
        thead
          tr
            th Status
            th Time
            th Name
            th Agent
            th(v-if="stats.length > 1") Operation
            th Command
        tbody
          tr(v-for="step in steps", :key="step.id")
            td
              span.tag.is-small(:class="replayStatusTagClass(step.status)") {{ getStatusName(step.status) }}
            td.has-text-grey.debrief-time {{ step.finish }}
            td.has-text-weight-bold {{ step.ability.name }}{{ step.cleanup ? ' (cleanup)' : '' }}
            td {{ step.paw }}
            td(v-if="stats.length > 1") {{ step.operation_name }}
            td
              button.button.is-small.is-dark(type="button", :aria-label="`Show the command of ${step.ability.name}`", @click="showCommand(step.id, step.operation_id, step.ability.name)") Show Command

    //- TTPs — TACTICS & TECHNIQUES
    div(v-show="activeTab === 'tactics'")
      .mb-3(v-for="{ id, name, order } in tacticOrders", v-show="order.length", :key="id")
        .debrief-ttp-label {{ stats.length > 1 ? `Order of the steps in ${name}` : 'Order of the steps' }}
        ol.debrief-order
          li(v-for="({ tactic, techniques }, place) in order", :key="place")
            .debrief-order-tactic {{ place + 1 }}. {{ tactic }}
            .debrief-ttp-item(v-for="technique in techniques", :key="technique") {{ technique }}
      .has-text-centered.py-4(v-if="!tacticsAndTechniques || Object.keys(tacticsAndTechniques).length === 0")
        p.has-text-grey No TTPs data available for this operation
        p.is-size-7.has-text-grey.mt-1 TTPs are populated when abilities are executed during an operation
      .debrief-ttp-grid(v-else)
        template(v-for="tactic in tacticsAndTechniques", :key="tactic.name")
          .debrief-ttp-card
            .debrief-ttp-header {{ tactic.name }}
            .debrief-ttp-body
              .debrief-ttp-section
                .debrief-ttp-label Techniques
                template(v-for="technique in Object.keys(tactic.techniques)", :key="technique")
                  .debrief-ttp-item
                    span.tag.is-small.is-dark.mr-1 {{ tactic.techniques[technique] }}
                    span {{ technique }}
              .debrief-ttp-section(v-if="tactic.steps && tactic.steps.length")
                .debrief-ttp-label Abilities
                template(v-for="step in tactic.steps", :key="step.operation")
                  .debrief-ttp-item.has-text-weight-bold(v-if="stats.length > 1") {{ step.operation }}
                  template(v-for="ability in step.abilities", :key="ability")
                    .debrief-ttp-item.has-text-grey {{ ability }}

    //- FACTS TABLE
    .table-container(v-show="activeTab === 'facts'")
      p.has-text-centered.has-text-grey.py-4(v-if="!facts") Waiting for the facts...
      p.has-text-centered.has-text-grey.py-4(v-else-if="!facts.length") No facts
      table.debrief-table(v-else)
        thead
          tr
            th Fact
            th Value
            th Found By
            th Leads To
            th(v-if="stats.length > 1") Operation
        tbody
          tr(v-for="fact in facts", :key="fact.id")
            td.debrief-fact.has-text-weight-bold {{ fact.name }}
            td {{ fact.attrs.value }}
            td {{ fact.attrs.collected_by.join(', ') || 'Given' }}
            td.debrief-fact
              div(v-for="{ edge, fact: target } in fact.leadsTo", :key="`${edge} ${target.id}`")
                span.has-text-grey {{ edge }}
                | {{ ` ${target.name}: ${target.attrs.value}` }}
            td(v-if="stats.length > 1") {{ fact.operation_name }}

  .modal(v-bind:class="{ 'is-active': showCommandModal }")
    .modal-background(@click="showCommandModal = false")
    .modal-card(ref="commandWindow" role="dialog" aria-modal="true" :aria-label="`Step: ${commandAbilityName}`")
      header.modal-card-head
        p.modal-card-title {{ `Step: ${commandAbilityName}` }}
      section.modal-card-body
        p Command
        pre {{ command }}
        p {{ `Standard Output${commandOutput.stdout ? '' : ': Nothing to show'}` }}
        template(v-if="commandOutput && commandOutput.stdout")
          pre.has-text-left.white-space-pre-line {{ commandOutput.stdout }}
        p {{ `Standard Error${commandOutput.stderr ? '' : ': Nothing to show'}` }}
        template(v-if="commandOutput && commandOutput.stderr")
          pre.has-text-left.white-space-pre-line.has-text-danger {{ commandOutput.stderr }}
      footer.modal-card-foot
        nav.level
          .level-left
          .level-right
            .level-item
              button.button.is-small(@click="showCommandModal = false") Close

  .modal(v-bind:class="{ 'is-active': showReportModal }")
    .modal-background(@click="showReportModal = false")
    .modal-card(ref="reportWindow" role="dialog" aria-modal="true" aria-label="Download Report as PDF")
      header.modal-card-head
        p.modal-card-title Download Report as PDF
      section.modal-card-body.content.mb-0
        h5 Report Header Logo
        p.help Select a logo to appear in the top right corner of each page.
        form(@submit.prevent)
          label.checkbox
            input(type="checkbox", v-model="useCustomLogo", @change="useCustomLogoChange")
            | Use custom logo
        .mt-3
        .columns(v-show="useCustomLogo")
          .column.is-6.m-0
            form(@submit.prevent)
              .field
                label.label Select a logo
                .control
                  .select.is-small.is-fullwidth
                    select(v-model="logoFilename", @change="logoUpload = null")
                      option(default, disabled, value="") Select a logo
                      template(v-for="logo in logos", :key="logo")
                        option(v-bind:value="logo") {{ logo }}
              .field
                .file.is-dark.is-small.is-fullwidth.debrief-upload
                  label.file-label
                    input.file-input(type="file", name="userLogo", accept="image/*", v-on:change="uploadLogo", ref="fileInput")
                    span.file-cta
                      span.file-icon
                        font-awesome-icon(icon="fas fa-upload")
                      span.file-label Upload new logo…
          .column.is-6.m-0.is-flex.is-align-items-center.is-justify-content-center
            template(v-if="logoFilename")
              img.debrief-logo(:alt="'Logo to use for report header'", :src="`/logodebrief/${logoFilename}`")
            p(v-else) Select a logo to see preview
        h5 Report Sections
        p.help Sections that are checked will be displayed in the report in order as shown in the list below.
        .mb-2
          button.button.is-small.is-dark(@click="selectAllReportSections") Select All
          |
          button.button.is-small.is-light.ml-2(@click="deselectAllReportSections") Deselect All
        table
          caption Sections to display in report
          thead
            tr
              th(scope="col")
              th(scope="col")
              th(scope="col")
          tbody
            template(v-for="(section, index) in reportSections", :key="section.key")
              tr
                td.is-narrow
                  .is-flex.is-flex-direction-column.is-align-items-center
                    button.debrief-move(v-if="index", type="button", :aria-label="`Move ${section.name} up`", @click="moveReportSectionOrder(index, index - 1)")
                      font-awesome-icon(icon="fas fa-chevron-up")
                    button.debrief-move(v-if="index < reportSections.length - 1", type="button", :aria-label="`Move ${section.name} down`", @click="moveReportSectionOrder(index, index + 1)")
                      font-awesome-icon(icon="fas fa-chevron-down")
                td
                  .is-flex.is-align-items-center
                    input(type="checkbox", v-bind:checked="activeReportSections.includes(section.key)", v-on:change="toggleReportSection(section.key)")
                td {{ section.name }}

      footer.modal-card-foot
        nav.level
          .level-left
            .level-item
              button.button.is-small(@click="showReportModal = false") Close
          .level-right
            .level-item
              button.button.is-small.is-primary(@click="downloadPDF") Download
</template>


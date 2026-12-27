// @ts-check
const { test, expect } = require('@playwright/test');

const PLUGIN_ROUTE = 'plugins/debrief'; // the page, below the address of Caldera

// ---------------------------------------------------------------------------
// Shared mock data
// ---------------------------------------------------------------------------
const MOCK_OPERATIONS = [
  { id: 'op-001', name: 'Test Operation Alpha', state: 'finished', planner: { name: 'atomic' }, objective: { name: 'default' }, start: '2025-01-01 00:00:00' },
  { id: 'op-002', name: 'Test Operation Beta', state: 'running', planner: { name: 'batch' }, objective: { name: 'custom-obj' }, start: '2025-01-02 12:00:00' },
];

const MOCK_AGENT = { paw: 'abc123', host: 'workstation1', platform: 'windows', username: 'admin', privilege: 'Elevated', exe_name: 'sandcat.exe' };

const MOCK_REPORT = {
  agents: [MOCK_AGENT],
  operations: [
    {
      id: 'op-001',
      name: 'Test Operation Alpha',
      state: 'finished',
      planner: { name: 'atomic' },
      objective: { name: 'default' },
      start: '2025-01-01 00:00:00',
      host_group: [
        MOCK_AGENT,
      ],
      chain: [
        {
          id: 'link-1', status: 0, finish: '2025-01-01 00:01:00', paw: 'abc123', command: 'd2hvYW1p', cleanup: 0,
          ability: { name: 'whoami', tactic: 'discovery', technique_name: 'System Owner/User Discovery' },
        },
      ],
    },
  ],
  ttps: {},
};

const MOCK_TOPOLOGY = {
  subnets: [{ cidr: '192.0.2.0/24', hosts: ['abc123'] }],
  hosts: {
    c2: { id: 'c2', hostname: 'C2 Server', ips: ['http://192.0.2.200:8888'], platform: 'server', compromised: true },
    abc123: { id: 'abc123', agent_paw: 'abc123', hostname: 'workstation1', ips: ['192.0.2.10'], platform: 'windows', compromised: true },
  },
  edges: [{ source: 'c2', target: 'abc123' }],
  steps_by_host: { abc123: [{ id: 'link-1', ability_name: 'whoami', tactic: 'discovery', status: 0, command: 'd2hvYW1p' }] },
  replay_sequence: [{ paw: 'abc123', step: { id: 'link-1', status: 0 }, index: 0 }],
  path_to_c2: { abc123: ['abc123', 'c2'] },
};

const MOCK_SECTIONS = {
  report_sections: [
    { key: 'main-summary', name: 'Main Summary' },
    { key: 'statistics', name: 'Statistics' },
    { key: 'agents', name: 'Agents' },
    { key: 'attackpath-graph', name: 'Attack Path Graph' },
    { key: 'steps-graph', name: 'Steps Graph' },
    { key: 'tactic-graph', name: 'Tactic Graph' },
    { key: 'technique-graph', name: 'Technique Graph' },
    { key: 'fact-graph', name: 'Fact Graph' },
    { key: 'tactic-technique-table', name: 'Tactic/Technique Table' },
    { key: 'steps-table', name: 'Steps Table' },
    { key: 'facts-table', name: 'Facts Table' },
  ],
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/**
 * Mock all standard debrief API routes. Pass `overrides` to replace or add
 * route handlers (keyed by glob pattern).
 */
async function mockDebriefRoutes(page, overrides = {}) {
  const defaults = {
    '**/api/v2/operations': (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_OPERATIONS) }),
    '**/api/v2/plugins/debrief/report': (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_REPORT) }),
    '**/api/v2/plugins/debrief/graph**': (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ nodes: [], links: [] }) }),
    '**/api/v2/plugins/debrief/topology**': (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_TOPOLOGY) }),
    '**/api/v2/plugins/debrief/sections': (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_SECTIONS) }),
    '**/api/v2/plugins/debrief/logos': (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ logos: [] }) }),
  };
  const routes = { ...defaults, ...overrides };
  for (const [pattern, handler] of Object.entries(routes)) {
    await page.route(pattern, handler);
  }
}

/** Navigate to the debrief plugin page and wait for the heading to appear. */
async function navigateToDebrief(page) {
  await page.goto(PLUGIN_ROUTE, { waitUntil: 'domcontentloaded' });
  await page.locator('h2', { hasText: 'Debrief' }).waitFor({ state: 'visible', timeout: 15_000 });
}

/** Select the first operation from the dropdown and wait for the report to load. */
async function selectFirstOperation(page) {
  const select = page.locator('select').first();
  await select.selectOption({ index: 1 });
  // Wait for the report API response to arrive
  await page.waitForResponse((resp) => resp.url().includes('/api/v2/plugins/debrief/report'), { timeout: 10_000 }).catch(() => {});
}

// ===========================================================================
// 1. Plugin page loads
// ===========================================================================
test.describe('Debrief plugin page load', () => {
  test('should display the Debrief heading', async ({ page }) => {
    await navigateToDebrief(page);
    await expect(page.locator('h2', { hasText: 'Debrief' })).toBeVisible();
  });

  test('should display campaign analytics description', async ({ page }) => {
    await navigateToDebrief(page);
    await expect(page.locator('text=Campaign Analytics')).toBeVisible({ timeout: 15_000 });
  });

  test('should render Download PDF Report button', async ({ page }) => {
    await navigateToDebrief(page);
    await expect(page.locator('button', { hasText: 'Download PDF Report' })).toBeVisible({ timeout: 15_000 });
  });

  test('should render Download Operation JSON button', async ({ page }) => {
    await navigateToDebrief(page);
    await expect(page.locator('button', { hasText: 'Download Operation JSON' })).toBeVisible({ timeout: 15_000 });
  });

  test('should have an operation select dropdown', async ({ page }) => {
    await navigateToDebrief(page);
    await expect(page.locator('select').first()).toBeVisible({ timeout: 15_000 });
  });

  test('should have a horizontal rule separator', async ({ page }) => {
    await navigateToDebrief(page);
    await expect(page.locator('hr').first()).toBeVisible({ timeout: 15_000 });
  });
});

// ===========================================================================
// 2. Operation selection for debrief
// ===========================================================================
test.describe('Debrief operation selection', () => {
  test('buttons should be disabled when no operation is selected', async ({ page }) => {
    await navigateToDebrief(page);
    await expect(page.locator('button', { hasText: 'Download PDF Report' })).toBeDisabled({ timeout: 15_000 });
    await expect(page.locator('button', { hasText: 'Download Operation JSON' })).toBeDisabled();
  });

  test('operations dropdown should populate from API', async ({ page }) => {
    await mockDebriefRoutes(page);
    await navigateToDebrief(page);
    const options = page.locator('select[aria-label="Operation"] option');
    // 1 disabled placeholder + 2 mock operations
    await expect(options).toHaveCount(3, { timeout: 15_000 });
  });

  test('selecting an operation should trigger report loading', async ({ page }) => {
    let reportRequested = false;
    await mockDebriefRoutes(page, {
      '**/api/v2/plugins/debrief/report': (route) => {
        reportRequested = true;
        return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_REPORT) });
      },
    });
    await navigateToDebrief(page);
    await selectFirstOperation(page);
    expect(reportRequested).toBeTruthy();
  });
});

// ===========================================================================
// 3. Report section display (tabs: stats, agents, steps, TTPs, facts)
// ===========================================================================
test.describe('Debrief report section display', () => {
  test('should show tabs when an operation is selected', async ({ page }) => {
    await mockDebriefRoutes(page);
    await navigateToDebrief(page);
    await selectFirstOperation(page);

    await expect(page.locator('.debrief-tabs a', { hasText: 'Stats' })).toBeVisible({ timeout: 10_000 });
    await expect(page.locator('.debrief-tabs a', { hasText: 'Agents' })).toBeVisible();
    await expect(page.locator('.debrief-tabs a', { hasText: 'Steps' })).toBeVisible();
    await expect(page.locator('.debrief-tabs a', { hasText: 'TTPs' })).toBeVisible();
    await expect(page.locator('.debrief-tabs a', { hasText: 'Facts' })).toBeVisible();
  });

  test('Stats tab should show operation statistics table headers', async ({ page }) => {
    await mockDebriefRoutes(page);
    await navigateToDebrief(page);
    await selectFirstOperation(page);

    await expect(page.locator('.debrief-table th', { hasText: 'Name' }).first()).toBeVisible({ timeout: 10_000 });
    await expect(page.locator('.debrief-table th', { hasText: 'State' }).first()).toBeVisible();
    await expect(page.locator('.debrief-table th', { hasText: 'Planner' }).first()).toBeVisible();
    await expect(page.locator('.debrief-table th', { hasText: 'Objective' }).first()).toBeVisible();
    await expect(page.locator('.debrief-table th', { hasText: 'Started' }).first()).toBeVisible();
  });
});

// ===========================================================================
// 4. PDF download button
// ===========================================================================
test.describe('Debrief PDF download', () => {
  test('PDF button should be disabled without operation selection', async ({ page }) => {
    await navigateToDebrief(page);
    await expect(page.locator('button', { hasText: 'Download PDF Report' })).toBeDisabled({ timeout: 15_000 });
  });

  test('clicking PDF button should open report modal', async ({ page }) => {
    await mockDebriefRoutes(page);
    await navigateToDebrief(page);
    await selectFirstOperation(page);

    await page.locator('button', { hasText: 'Download PDF Report' }).click();
    await expect(page.locator('.modal.is-active')).toBeVisible({ timeout: 5_000 });
    await expect(page.locator('text=Download Report as PDF')).toBeVisible();
  });

  test('report modal should have Report Sections heading', async ({ page }) => {
    await mockDebriefRoutes(page);
    await navigateToDebrief(page);
    await selectFirstOperation(page);

    await page.locator('button', { hasText: 'Download PDF Report' }).click();
    await expect(page.locator('h5', { hasText: 'Report Sections' })).toBeVisible({ timeout: 5_000 });
  });

  test('report modal should show custom logo checkbox', async ({ page }) => {
    await mockDebriefRoutes(page);
    await navigateToDebrief(page);
    await selectFirstOperation(page);

    await page.locator('button', { hasText: 'Download PDF Report' }).click();
    await expect(page.locator('text=Use custom logo')).toBeVisible({ timeout: 5_000 });
  });

  test('report modal Download button triggers PDF API call', async ({ page }) => {
    let pdfRequested = false;
    await mockDebriefRoutes(page, {
      '**/api/v2/plugins/debrief/pdf': (route) => {
        pdfRequested = true;
        return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ filename: 'debrief-report.pdf', pdf_bytes: '' }) });
      },
    });
    await navigateToDebrief(page);
    await selectFirstOperation(page);

    await page.locator('button', { hasText: 'Download PDF Report' }).click();
    await page.locator('.modal.is-active').waitFor({ state: 'visible', timeout: 5_000 });
    const downloadBtn = page.locator('.modal.is-active button', { hasText: 'Download' });
    await downloadBtn.click();
    await page.waitForResponse((resp) => resp.url().includes('/api/v2/plugins/debrief/pdf'), { timeout: 10_000 }).catch(() => {});
    expect(pdfRequested).toBeTruthy();
  });
});

// ===========================================================================
// 5. JSON export
// ===========================================================================
test.describe('Debrief JSON export', () => {
  test('JSON button should be disabled without operation selection', async ({ page }) => {
    await navigateToDebrief(page);
    await expect(page.locator('button', { hasText: 'Download Operation JSON' })).toBeDisabled({ timeout: 15_000 });
  });

  test('clicking JSON button should trigger JSON API call', async ({ page }) => {
    let jsonRequested = false;
    await mockDebriefRoutes(page, {
      '**/api/v2/plugins/debrief/json': (route) => {
        jsonRequested = true;
        return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ filename: 'debrief-report', operations: [] }) });
      },
    });
    await navigateToDebrief(page);
    await selectFirstOperation(page);

    await page.locator('button', { hasText: 'Download Operation JSON' }).click();
    await page.waitForResponse((resp) => resp.url().includes('/api/v2/plugins/debrief/json'), { timeout: 10_000 }).catch(() => {});
    expect(jsonRequested).toBeTruthy();
  });
});

// ===========================================================================
// 6. The map of the network
// ===========================================================================
test.describe('Debrief map', () => {
  test('should have the buttons of the replay', async ({ page }) => {
    await mockDebriefRoutes(page);
    await navigateToDebrief(page);
    await selectFirstOperation(page);

    // Playback buttons: fast-backward, backward, play/pause, forward, fast-forward
    await expect(page.locator('.topo-controls button')).toHaveCount(5, { timeout: 15_000 });
  });

  test('a host opens its steps with the mouse and with the keyboard', async ({ page }) => {
    await mockDebriefRoutes(page);
    await navigateToDebrief(page);
    await selectFirstOperation(page);
    await page.locator('.topo-controls button').last().click();

    const host = page.locator('.topo-host', { hasText: 'workstation1' });
    const panel = page.locator('.topo-detail');
    await host.click();
    await expect(panel).toContainText('whoami', { timeout: 5_000 });
    await panel.locator('.delete').click();
    await expect(panel).toHaveCount(0);
    await host.press('Enter');
    await expect(panel).toContainText('whoami');
  });
});

// ===========================================================================
// 7. Error states
// ===========================================================================
test.describe('Debrief error states', () => {
  test('should handle no operations gracefully', async ({ page }) => {
    await mockDebriefRoutes(page, {
      '**/api/v2/operations': (route) =>
        route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) }),
    });
    await navigateToDebrief(page);
    await expect(page.locator('h2', { hasText: 'Debrief' })).toBeVisible();
    const options = page.locator('select option:not([disabled])');
    await expect(options).toHaveCount(0);
  });

  test('should handle operations API failure gracefully', async ({ page }) => {
    await mockDebriefRoutes(page, {
      '**/api/v2/operations': (route) =>
        route.fulfill({ status: 500, body: 'Server Error' }),
    });
    await navigateToDebrief(page);
    await expect(page.locator('h2', { hasText: 'Debrief' })).toBeVisible();
  });

  test('should handle report API failure gracefully', async ({ page }) => {
    await mockDebriefRoutes(page, {
      '**/api/v2/plugins/debrief/report': (route) =>
        route.fulfill({ status: 500, body: 'Report generation failed' }),
    });
    await navigateToDebrief(page);
    await selectFirstOperation(page);
    await expect(page.locator('h2', { hasText: 'Debrief' })).toBeVisible();
  });

  test('should handle PDF download failure gracefully', async ({ page }) => {
    await mockDebriefRoutes(page, {
      '**/api/v2/plugins/debrief/pdf': (route) =>
        route.fulfill({ status: 500, body: 'PDF generation failed' }),
    });
    await navigateToDebrief(page);
    await selectFirstOperation(page);

    await page.locator('button', { hasText: 'Download PDF Report' }).click();
    await page.locator('.modal.is-active').waitFor({ state: 'visible', timeout: 5_000 });
    const downloadBtn = page.locator('.modal.is-active button', { hasText: 'Download' });
    await downloadBtn.click();
    await page.waitForResponse((resp) => resp.url().includes('/api/v2/plugins/debrief/pdf'), { timeout: 10_000 }).catch(() => {});
    await expect(page.locator('h2', { hasText: 'Debrief' })).toBeVisible();
  });

  test('should handle JSON export failure gracefully', async ({ page }) => {
    await mockDebriefRoutes(page, {
      '**/api/v2/plugins/debrief/json': (route) =>
        route.fulfill({ status: 500, body: 'JSON export failed' }),
    });
    await navigateToDebrief(page);
    await selectFirstOperation(page);

    await page.locator('button', { hasText: 'Download Operation JSON' }).click();
    await page.waitForResponse((resp) => resp.url().includes('/api/v2/plugins/debrief/json'), { timeout: 10_000 }).catch(() => {});
    await expect(page.locator('h2', { hasText: 'Debrief' })).toBeVisible();
  });

  test('should handle network timeout on operations API', async ({ page }) => {
    await mockDebriefRoutes(page, {
      '**/api/v2/operations': (route) => route.abort('timedout'),
    });
    await navigateToDebrief(page);
    // Page should not crash — heading still visible and no operations loaded
    await expect(page.locator('h2', { hasText: 'Debrief' })).toBeVisible();
    const options = page.locator('select option:not([disabled])');
    await expect(options).toHaveCount(0);
  });
});

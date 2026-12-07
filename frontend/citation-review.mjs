import { chromium, expect } from '@playwright/test';
import { deepEqual, ok } from 'node:assert/strict';
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';

const base = 'http://localhost:5173';
const root = path.resolve(import.meta.dirname, '..');
const output = path.join(root, '.cache', 'ui');
const publicUrl = 'https://www.reuters.com/business/fixture?b=2&a=1&utm_source=fixture';
const fullSummary = 'Priya confirmed that operations is reviewing document processing.\nShe asked to discuss how the team handles supplier paperwork during peak weeks.';
const approvedClaim = 'Offers a 30-day pilot for qualified accounts.';
const taskDescription = 'Ask Priya which routing exceptions need manual review.';
const taskDue = '2026-12-09T15:00:00+05:30';
const fixtureSources = {
  'crm:account:internal-account': { label: 'internal-account', data: { name: 'Northwind Traders', industry: 'Logistics', employee_count: 360, id: 'internal-account' } },
  'crm:activity:internal-activity': { data: { occurred_at: '2026-11-12T09:30:00Z', type: 'email_reply', summary: fullSummary, id: 'internal-activity' } },
  'web:1': { url: publicUrl, data: { title: 'Northwind business update', snippet: 'Fixture public update', date: 'December 2, 2026' } },
  'web:2': { url: 'https://reuters.com/business/fixture/?a=1&b=2&gclid=abc#story', data: { title: 'Duplicate article' } },
  'playbook:claims': { data: { pilot: approvedClaim } },
  'crm:task:internal-task': { data: { description: taskDescription, status: 'open', due_at: taskDue, id: 'internal-task', lead_id: 'internal-lead', owner_rep_id: 'internal-owner' } },
  'web:script': { url: 'javascript:alert(1)' },
  'web:local': { url: 'http://127.0.0.1/' },
  'web:credentials': { url: 'https://someone@reuters.com/fixture' },
  'web:internal': { url: 'https://portal.internal/fixture' },
  'web:synthetic': { url: 'https://northwind.example/fixture' },
  'web:port': { url: 'https://reuters.com:8080/fixture' },
};
const fixtureReply = {
  kind: 'answer',
  title: 'Northwind call brief',
  claims: [
    { text: 'Northwind is a logistics company.', sources: ['crm:account:internal-account', 'crm:account:internal-account'] },
    { text: 'Priya replied by email.', sources: ['crm:activity:internal-activity'] },
    { text: 'A public article describes the update.', sources: ['web:1', 'web:2', 'web:missing', ...Object.keys(fixtureSources).filter(ref => /^web:[a-z]/.test(ref))] },
    { text: 'A reminder is open for the next discussion.', sources: ['crm:task:internal-task'] },
  ],
  talking_points: [{ text: approvedClaim, sources: ['playbook:claims'] }],
  citations: Object.keys(fixtureSources),
  sources: fixtureSources,
  trace_url: 'https://portal.internal/traces/internal-trace',
};
const screenshots = [];
const errors = [];
const unhandled = [];

async function capture(page, name) {
  const filename = `citations-${name}.png`;
  await page.screenshot({ path: path.join(output, filename), animations: 'disabled' });
  screenshots.push(path.join('.cache', 'ui', filename));
}

async function loadFixture(page) {
  page.on('pageerror', error => errors.push(error.message));
  await page.route(/\/(auth|conversations|assistant|api)(\/|$)/, async route => {
    const request = route.request();
    const resource = new URL(request.url()).pathname;
    const method = request.method();
    if (resource === '/auth/me') return route.fulfill({ json: { name: 'Miguel Ortiz' } });
    if (resource === '/conversations' && method === 'GET') return route.fulfill({ json: [] });
    if (resource === '/conversations' && method === 'POST') return route.fulfill({ json: { id: 'fixture' } });
    if (resource === '/conversations/fixture/messages' && method === 'POST') return route.fulfill({ json: fixtureReply });
    unhandled.push({ resource, method });
    return route.fulfill({ status: 404, json: {} });
  });
  await page.goto(base);
  await page.getByRole('textbox', { name: 'Message' }).fill('Prepare a call brief');
  await page.getByRole('button', { name: 'Send', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Northwind call brief' })).toBeVisible();
  await expect(page.locator('.citation')).toHaveCount(5);
  await expect(page.getByRole('button', { name: 'View all sources (5)' })).toBeVisible();
}

await mkdir(output, { recursive: true });
await mkdir(path.join(root, 'eval_reports'), { recursive: true });
const browser = await chromium.launch({ channel: 'msedge', headless: true });
try {
  const desktop = await browser.newPage({ viewport: { width: 1440, height: 950 } });
  await loadFixture(desktop);
  await capture(desktop, 'desktop-inline');
  const activity = desktop.getByRole('button', { name: /^Source 2: Email reply/ });
  await activity.focus();
  await desktop.keyboard.press('Enter');
  const panel = desktop.getByRole('dialog', { name: 'Sources' });
  const activityHeading = panel.getByRole('heading', { name: /^Email reply/ });
  await expect(panel).toBeVisible();
  await expect(activityHeading).toBeFocused();
  const details = activityHeading.locator('..');
  await expect(details.locator('dt')).toHaveText(['Date', 'Type', 'Summary']);
  await expect(details.locator('dd').nth(2)).toHaveJSProperty('textContent', fullSummary);
  await expect(details.getByRole('link')).toHaveCount(0);
  await desktop.keyboard.press('Escape');
  await expect(panel).toBeHidden();
  await expect(activity).toBeFocused();

  const task = desktop.getByRole('button', { name: /^Source 4: CRM task/ });
  await task.focus();
  await desktop.keyboard.press('Enter');
  const taskHeading = panel.getByRole('heading', { name: 'CRM task', exact: true });
  await expect(taskHeading).toBeFocused();
  const taskDetails = taskHeading.locator('..');
  await expect(taskDetails.locator('dt')).toHaveText(['Description', 'Status', 'Due']);
  await expect(taskDetails.locator('dd')).toHaveText([taskDescription, 'Open', taskDue]);
  await expect(taskDetails.getByRole('link')).toHaveCount(0);
  await capture(desktop, 'desktop-task');
  await desktop.keyboard.press('Escape');
  await expect(panel).toBeHidden();
  await expect(task).toBeFocused();

  const viewAll = desktop.getByRole('button', { name: 'View all sources (5)' });
  await viewAll.focus();
  await desktop.keyboard.press('Space');
  await expect(panel.getByRole('heading', { name: 'Sources', exact: true })).toBeFocused();
  await desktop.keyboard.press('Tab');
  await expect(panel.getByRole('button', { name: 'Close' })).toBeFocused();
  await desktop.keyboard.press('Tab');
  const publicLink = panel.getByRole('link', { name: /reuters.com/ });
  await expect(publicLink).toBeFocused();
  await expect(publicLink).toHaveAttribute('href', publicUrl);
  await expect(publicLink).toHaveAttribute('target', '_blank');
  await expect(panel.getByRole('link')).toHaveCount(1);
  await expect(desktop.locator('article .help')).toHaveAttribute('href', fixtureReply.trace_url);
  await expect(panel.getByText('Fixture public update', { exact: true })).toBeVisible();
  await expect(panel.getByRole('listitem')).toHaveText(approvedClaim);
  await expect(panel.getByText('Logistics', { exact: true })).toBeVisible();
  await expect(desktop.locator('body')).not.toContainText(/internal-account|internal-activity|internal-task|internal-lead|internal-owner|internal-trace|Duplicate article/);
  await capture(desktop, 'desktop-panel');
  await panel.getByRole('button', { name: 'Close' }).click();
  await expect(viewAll).toBeFocused();

  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  await loadFixture(mobile);
  await mobile.getByRole('button', { name: /^Source 2: Email reply/ }).tap();
  const mobilePanel = mobile.getByRole('dialog', { name: 'Sources' });
  await expect(mobilePanel).toBeInViewport({ ratio: 1 });
  await expect(mobilePanel.getByRole('heading', { name: /^Email reply/ })).toBeInViewport();
  const layout = await mobilePanel.evaluate(dialog => ({
    documentFits: document.documentElement.scrollWidth <= window.innerWidth,
    panelFits: dialog.scrollWidth <= dialog.clientWidth,
    panelCanScroll: dialog.scrollHeight > dialog.clientHeight,
    triggerHeight: document.querySelector('.citation').getBoundingClientRect().height,
  }));
  ok(layout.documentFits && layout.panelFits && layout.panelCanScroll && layout.triggerHeight >= 44, JSON.stringify(layout));
  await mobilePanel.getByRole('button', { name: 'Close' }).tap();
  await expect(mobilePanel).toBeHidden();
  await mobile.getByRole('button', { name: /^Source 2: Email reply/ }).click();
  await expect(mobilePanel).toBeVisible();
  await capture(mobile, 'mobile-panel');
  await mobilePanel.getByRole('button', { name: 'Close' }).tap();
  await mobile.getByRole('button', { name: /^Source 4: CRM task/ }).tap();
  await expect(mobilePanel.getByRole('heading', { name: 'CRM task', exact: true })).toBeInViewport();
  const mobileDue = mobilePanel.getByText(taskDue, { exact: true });
  await mobileDue.scrollIntoViewIfNeeded();
  await expect(mobilePanel.getByText(taskDescription, { exact: true })).toBeInViewport();
  await expect(mobilePanel.getByText('Open', { exact: true })).toBeInViewport();
  await expect(mobileDue).toBeInViewport();
  await capture(mobile, 'mobile-task');

  deepEqual(errors, []);
  deepEqual(unhandled, []);
  const report = {
    verified_at: new Date().toISOString(), fixture_only: true, browser: 'Microsoft Edge',
    checks: {
      deduplicated_refs_and_tracking_variants: true,
      missing_and_unsafe_urls_hidden: true,
      business_labels_and_crm_activity_details: true,
      crm_task_description_status_due_without_internal_ids: true,
      mobile_crm_task_source_details: true,
      exact_playbook_and_public_excerpts: true,
      public_link_destination_and_no_crm_links: true,
      turn_trace_access_remains_separate: true,
      keyboard_open_focus_navigation_escape_and_restore: true,
      mobile_390_contained_scroll_and_touch: true,
      javascript_errors: errors.length, unexpected_backend_requests: unhandled.length,
    },
    screenshots,
  };
  await writeFile(path.join(root, 'eval_reports', 'browser-citation-review.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify(report, null, 2));
} finally {
  await browser.close();
}

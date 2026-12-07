import { chromium, expect } from '@playwright/test';
import { deepEqual, equal, ok } from 'node:assert/strict';
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';

const base = 'http://localhost:5173';
const root = path.resolve(import.meta.dirname, '..');
const output = path.join(root, '.cache', 'ui');
const conversation = { id: 'ui-fixture', title: 'Northwind account research' };
const rep = { id: 'r2', name: 'Miguel Ortiz', segment: 'ENT-Central' };
const candidates = [
  {
    candidate_ref: 'private-ref-one', name: 'Northwind Traders', full_name: 'Priya Shah',
    title: 'VP Operations', domain: 'northwindtraders.example', lead_id: 'technical-lead-one',
  },
  {
    candidate_ref: 'private-ref-two', name: 'Northwind Services', full_name: 'Pat Jones',
    title: 'Supply Chain Director', domain: 'northwind-distribution-services-international.example',
    lead_id: 'technical-lead-two',
  },
];
const invalidCopy = [
  /\bfieldnote\b/i,
  /\bconfirm target\b/i,
  /\ba little context goes a long way\b/i,
  /\bthis does not approve crm changes\b/i,
  /\btechnical-lead-(?:one|two)\b/i,
];

function deferred() {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  return { promise, resolve };
}

function watchPage(page) {
  const errors = [];
  const unhandled = [];
  const selections = [];
  const failedSelection = deferred();
  const successfulSelection = deferred();
  let signedIn = false;
  let created = false;
  page.on('pageerror', error => errors.push(error.message));

  const install = page.route(/\/(auth|conversations|assistant|api)(\/|$)/, async route => {
    const request = route.request();
    const resource = new URL(request.url()).pathname;
    const method = request.method();
    const respond = (json, status = 200) => route.fulfill({ status, json });
    if (resource === '/auth/me' && method === 'GET') {
      return signedIn ? respond(rep) : respond({ error: { message: 'Sign in' } }, 401);
    }
    if (resource === '/auth/login' && method === 'POST') {
      deepEqual(request.postDataJSON(), { username: 'miguel', password: 'fixture-only' });
      signedIn = true;
      return respond({ rep });
    }
    if (resource === '/conversations' && method === 'GET') return respond(created ? [conversation] : []);
    if (resource === '/conversations' && method === 'POST') {
      created = true;
      return respond(conversation);
    }
    if (resource === '/conversations/ui-fixture/messages' && method === 'POST') {
      const body = request.postDataJSON();
      ok(body.request_id);
      equal(body.mode, 'live');
      return respond({
        kind: 'target_confirmation',
        text: 'Confirm the target before retrieving its business details.',
        pending_id: 'ui-selection',
        selected: body.message.includes('recommended') ? candidates[0].candidate_ref : null,
        candidates: body.message.includes('single match') ? candidates.slice(0, 1) : candidates,
      });
    }
    if (resource === '/conversations/ui-fixture/select' && method === 'POST') {
      selections.push(request.postDataJSON());
      if (selections.length === 1) {
        await failedSelection.promise;
        return respond({ error: { message: 'Could not load this contact. Try again.' } }, 503);
      }
      await successfulSelection.promise;
      return respond({ kind: 'conversation', text: 'Pat Jones selected in this browser fixture.' });
    }
    unhandled.push({ method, resource });
    return respond({ error: { message: 'Unhandled UI fixture request' } }, 404);
  });
  return { install, errors, unhandled, selections, failedSelection, successfulSelection };
}

async function checkCopy(page) {
  const visibleText = await page.locator('body').innerText();
  for (const pattern of invalidCopy) {
    ok(!pattern.test(visibleText), `Unexpected visible UI text matching ${pattern}`);
  }
}

async function checkWidth(page) {
  const dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    document: document.documentElement.scrollWidth,
    threadWidth: document.querySelector('.thread')?.clientWidth || 0,
    threadContent: document.querySelector('.thread')?.scrollWidth || 0,
  }));
  ok(dimensions.document <= dimensions.viewport, JSON.stringify(dimensions));
  ok(dimensions.threadContent <= dimensions.threadWidth, JSON.stringify(dimensions));
}

async function screenshot(page, screen, viewport, screenshots) {
  const name = `business-ui-${screen}-${viewport}.png`;
  await page.screenshot({ path: path.join(output, name), fullPage: true, animations: 'disabled' });
  screenshots.push(path.join('.cache', 'ui', name));
}

async function openFixture(page, viewport, screenshots) {
  const fixture = watchPage(page);
  await fixture.install;
  await page.goto(base);
  await expect(page.getByLabel('Username', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Password', { exact: true })).toBeVisible();
  await checkCopy(page);
  await checkWidth(page);
  await screenshot(page, 'login', viewport, screenshots);

  await page.getByLabel('Username', { exact: true }).fill('miguel');
  await page.getByLabel('Password', { exact: true }).fill('fixture-only');
  await page.locator('form').filter({ has: page.getByLabel('Password', { exact: true }) })
    .getByRole('button').click();
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Prepare for a call' })).toBeVisible();
  await checkCopy(page);
  await checkWidth(page);
  await screenshot(page, 'welcome', viewport, screenshots);
  return fixture;
}

async function showCandidates(page, recommendation, single = false) {
  await page.getByLabel('Message', { exact: true }).fill(
    single ? 'Find the single match for Northwind.' :
      recommendation ? 'Find the recommended contact at Northwind.' : 'Find the right Northwind contact.',
  );
  await page.getByRole('button', { name: 'Send', exact: true }).click();
  const dropdown = page.getByRole('combobox', { name: 'Available companies and contacts' });
  await expect(dropdown).toBeVisible();
  const card = page.locator('article').filter({ has: dropdown });
  const submit = card.getByRole('button', { name: /continue|confirm|use/i });
  await expect(submit).toBeVisible();
  const matches = single ? candidates.slice(0, 1) : candidates;
  await expect(dropdown.locator('option')).toHaveText([
    'Choose a match', ...matches.map(candidate => `${candidate.name} · ${candidate.full_name}`),
  ]);
  await checkCopy(page);
  return { dropdown, card, submit };
}

async function checkDetails(dropdown, card, candidate) {
  await expect(dropdown).toHaveValue(candidate.candidate_ref);
  await expect(card.locator('dt')).toHaveText(['Company', 'Contact', 'Role', 'Website domain']);
  await expect(card.locator('dd')).toHaveText([candidate.name, candidate.full_name, candidate.title, candidate.domain]);
  const body = await card.innerText();
  ok(!body.includes(candidate.lead_id));
}

await mkdir(output, { recursive: true });
await mkdir(path.join(root, 'eval_reports'), { recursive: true });
const browser = await chromium.launch({ channel: 'msedge', headless: true });
const screenshots = [];
try {
  const desktop = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const fixture = await openFixture(desktop, 'desktop', screenshots);
  const card = await showCandidates(desktop, false);
  await expect(card.dropdown).toHaveValue('');
  await expect(card.submit).toBeDisabled();
  await card.dropdown.selectOption(candidates[0].candidate_ref);
  await checkDetails(card.dropdown, card.card, candidates[0]);
  await card.dropdown.selectOption(candidates[1].candidate_ref);
  await checkDetails(card.dropdown, card.card, candidates[1]);
  await screenshot(desktop, 'selection', 'desktop', screenshots);

  await card.submit.click();
  await expect.poll(() => fixture.selections.length).toBe(1);
  await expect(card.dropdown).toBeDisabled();
  await expect(card.submit).toBeDisabled();
  fixture.failedSelection.resolve();
  await expect(desktop.getByRole('alert')).toContainText('Could not load this contact');
  await expect(card.submit).toBeEnabled();
  await expect(card.dropdown).toBeEnabled();
  await expect(card.dropdown).toHaveValue(candidates[1].candidate_ref);

  await card.submit.click();
  await expect.poll(() => fixture.selections.length).toBe(2);
  await expect(card.dropdown).toBeDisabled();
  await expect(card.submit).toBeDisabled();
  fixture.successfulSelection.resolve();
  await expect(desktop.getByText('Pat Jones selected in this browser fixture.')).toBeVisible();
  await expect(card.dropdown).toBeDisabled();
  await expect(card.card.getByRole('status')).toContainText('Selected Northwind Services');
  for (const { pending_id, candidate_ref, request_id } of fixture.selections) {
    deepEqual({ pending_id, candidate_ref }, { pending_id: 'ui-selection', candidate_ref: candidates[1].candidate_ref });
    ok(request_id);
  }
  await desktop.getByRole('button', { name: 'New chat' }).click();
  const single = await showCandidates(desktop, false, true);
  await expect(single.dropdown).toHaveValue('');
  await expect(single.submit).toBeDisabled();

  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const mobileFixture = await openFixture(mobile, 'mobile', screenshots);
  const mobileCard = await showCandidates(mobile, true);
  await checkDetails(mobileCard.dropdown, mobileCard.card, candidates[0]);
  await mobileCard.dropdown.selectOption(candidates[1].candidate_ref);
  await checkDetails(mobileCard.dropdown, mobileCard.card, candidates[1]);
  await checkWidth(mobile);
  const widths = await mobileCard.card.locator('dd').evaluateAll(nodes =>
    nodes.map(node => node.getBoundingClientRect().width));
  ok(widths[2] > widths[0] && widths[3] > widths[0], 'Role and website should use full mobile detail width');
  await mobileCard.submit.scrollIntoViewIfNeeded();
  await expect(mobileCard.submit).toBeInViewport({ ratio: 1 });
  await mobileCard.submit.click({ trial: true });
  await screenshot(mobile, 'selection', 'mobile', screenshots);

  deepEqual([...fixture.unhandled, ...mobileFixture.unhandled], []);
  deepEqual([...fixture.errors, ...mobileFixture.errors], []);
  const report = {
    verified_at: new Date().toISOString(),
    fixture_only: true,
    checks: {
      login_and_welcome_copy: true,
      no_recommendation_starts_unselected: true,
      one_candidate_without_recommendation_starts_unselected: true,
      option_labels_show_company_and_contact_only: true,
      recommendation_preselects_candidate: true,
      candidate_details_follow_selection: true,
      select_request_matches_candidate: true,
      controls_lock_while_submitting: true,
      failed_selection_can_retry: true,
      successful_selection_locks_card: true,
      mobile_390_no_overflow: true,
      mobile_action_scrolls_into_reach: true,
      mobile_role_and_domain_full_width: true,
      javascript_errors: 0,
      unexpected_backend_requests: 0,
    },
    screenshots,
  };
  const reportPath = path.join(root, 'eval_reports', 'browser-ui-review.json');
  await writeFile(reportPath, JSON.stringify(report, null, 2) + '\n', 'utf8');
  console.log(JSON.stringify(report, null, 2));
} finally {
  await browser.close();
}

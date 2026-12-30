#!/usr/bin/env node
// Capture the manifest's shots in one authenticated Chromium session.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const ONLY = new Set((process.env.ONLY || '').split(',').map(s => s.trim()).filter(Boolean));
const wanted = name => ONLY.size === 0 || ONLY.has(name);

function stringField(value, field) {
  if (typeof value !== 'string' || value.length === 0) {
    throw new Error(`manifest field ${field} must be a non-empty string`);
  }
  return value;
}

function loadManifest() {
  const file = process.env.SHOTS_MANIFEST;
  if (!file) throw new Error('SHOTS_MANIFEST must be set');
  const manifest = JSON.parse(fs.readFileSync(file, 'utf8'));
  stringField(manifest.base_url, 'base_url');
  stringField(manifest.out_dir, 'out_dir');
  stringField(manifest.repository, 'repository');
  stringField(manifest.password_repository, 'password_repository');
  if (!['string', 'number'].includes(typeof manifest.job_id) || String(manifest.job_id).length === 0) {
    throw new Error('manifest field job_id must be a string or number');
  }
  if (!Array.isArray(manifest.shots) || manifest.shots.length === 0) {
    throw new Error('manifest field shots must be a non-empty array');
  }
  for (const shot of manifest.shots) {
    stringField(shot.name, 'shot.name');
    stringField(shot.path, `shot ${shot.name} path`);
    stringField(shot.ready, `shot ${shot.name} ready`);
    if (path.basename(shot.name) !== shot.name || ['.', '..'].includes(shot.name)) {
      throw new Error(`unsafe shot name: ${shot.name}`);
    }
    if (!shot.path.startsWith('/')) throw new Error(`shot ${shot.name} path must start with /`);
    if (shot.text !== undefined) stringField(shot.text, `shot ${shot.name} text`);
    if (shot.scroll !== undefined) stringField(shot.scroll, `shot ${shot.name} scroll`);
    if (shot.full_page !== undefined && typeof shot.full_page !== 'boolean') {
      throw new Error(`shot ${shot.name} full_page must be boolean`);
    }
    if (shot.action !== undefined && !['login', 'preview'].includes(shot.action)) {
      throw new Error(`shot ${shot.name} has unknown action ${shot.action}`);
    }
  }
  return manifest;
}

function shotPath(shot, manifest) {
  const values = {
    repository: manifest.repository,
    password_repository: manifest.password_repository,
    job_id: String(manifest.job_id),
  };
  return shot.path.replace(/\{(repository|password_repository|job_id)\}/g,
    (_, key) => encodeURIComponent(values[key]));
}

async function waitForText(page, text) {
  await page.getByText(text, { exact: false }).first().waitFor({ state: 'visible' });
}

async function assertShot(page, shot) {
  await page.waitForSelector(shot.ready, { state: 'visible' });
  if (shot.text) await waitForText(page, shot.text);
}

async function open(page, manifest, shot) {
  const base = manifest.base_url.replace(/\/+$/, '') + '/';
  const response = await page.goto(new URL(shotPath(shot, manifest), base).href, { waitUntil: 'load' });
  if (!response || !response.ok()) {
    throw new Error(`shot ${shot.name}: navigation failed with HTTP ${response ? response.status() : 'no response'}`);
  }
}

async function capture(page, shot, outDir) {
  if (!wanted(shot.name)) return;
  if (shot.scroll) {
    const target = page.locator(shot.scroll);
    await target.waitFor({ state: 'visible' });
    await target.scrollIntoViewIfNeeded();
  }
  const file = path.join(outDir, `${shot.name}.png`);
  await page.screenshot({ path: file, type: 'png', fullPage: shot.full_page === true });
  console.log(`ok ${shot.name}.png`);
}

async function login(page) {
  await page.fill('input[name=password]', process.env.DEMO_ADMIN_PASSWORD || 'demo-admin-password');
  const [response] = await Promise.all([
    page.waitForNavigation({ waitUntil: 'load' }),
    page.click('form[action="/login"] button[type=submit]'),
  ]);
  if (response && !response.ok()) throw new Error(`login failed with HTTP ${response.status()}`);
  if (new URL(page.url()).pathname !== '/') throw new Error(`login did not reach the overview: ${page.url()}`);
  await page.waitForSelector('nav.main', { state: 'visible' });
  console.log('ok login');
}

async function reseal(page) {
  const [response] = await Promise.all([
    page.waitForNavigation({ waitUntil: 'load' }),
    page.click('form[action="/seal"] button[type=submit]'),
  ]);
  if (response && !response.ok()) throw new Error(`reseal failed with HTTP ${response.status()}`);
  if (new URL(page.url()).pathname !== '/login') throw new Error(`reseal did not reach login: ${page.url()}`);
  await page.waitForSelector('form[action="/login"]', { state: 'visible' });
  console.log('ok reseal');
}

async function preview(page) {
  const [response] = await Promise.all([
    page.waitForNavigation({ waitUntil: 'load' }),
    page.getByRole('button', { name: 'Preview these values', exact: true }).click(),
  ]);
  if (response && !response.ok()) throw new Error(`preview failed with HTTP ${response.status()}`);
  await page.waitForSelector('.preview', { state: 'visible' });
  await waitForText(page, 'Nothing has been changed.');
}

async function main() {
  const manifest = loadManifest();
  fs.mkdirSync(manifest.out_dir, { recursive: true });
  const browser = await chromium.launch({ args: ['--no-sandbox', '--disable-dev-shm-usage'] });
  const browserErrors = [];
  const checkBrowserErrors = () => {
    if (browserErrors.length > 0) {
      throw new Error(`browser error: ${browserErrors.map(error => error.message).join('; ')}`);
    }
  };

  try {
    const context = await browser.newContext({ viewport: { width: 1280, height: 720 } });
    const page = await context.newPage();
    page.setDefaultTimeout(30000);
    page.on('pageerror', error => browserErrors.push(error));

    for (let index = 0; index < manifest.shots.length; index++) {
      const shot = manifest.shots[index];
      if (index === 0 && (shot.name !== 'login' || shot.action !== 'login')) {
        throw new Error('the first shot must be login with action=login');
      }
      if (index > 0 && shot.action === 'login') throw new Error('only the first shot may log in');

      await open(page, manifest, shot);
      if (index === 0) {
        if (await page.getByText('BelayPoint is sealed', { exact: false }).count() === 0) {
          await login(page);
          await reseal(page);
        }
        await assertShot(page, shot);
        await capture(page, shot, manifest.out_dir);
        await login(page);
      } else {
        if (new URL(page.url()).pathname === '/login') {
          throw new Error(`shot ${shot.name} requires an authenticated session`);
        }
        if (shot.action === 'preview') await preview(page);
        await assertShot(page, shot);
        await capture(page, shot, manifest.out_dir);
      }
      checkBrowserErrors();
    }
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error.stack || error);
  process.exitCode = 1;
});

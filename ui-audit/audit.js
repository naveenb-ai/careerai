// READ-ONLY UI audit: navigates every route, captures console messages,
// network requests (status, shapes), DOM observations.
// Writes findings to ui-audit-data.json. Modifies nothing on the server.
const { chromium } = require('playwright');
const fs = require('fs');

const BASE = 'http://localhost:5173';
const EMAIL = 'unclejohnn34@gmail.com';
const PASSWORD = 'Unclejohn@saron1234';

const ROUTES = [
  { name: 'Dashboard', url: '/' },
  { name: 'Resume Analyzer', url: '/resume-analyzer' },
  { name: 'Internships', url: '/internships' },
  { name: 'Career Paths', url: '/career-paths' },
  { name: 'Applications', url: '/applications' },
  { name: 'Interview Prep', url: '/interview-prep' },
  { name: 'Cover Letter', url: '/cover-letter' },
  { name: 'LinkedIn Analyzer', url: '/linkedin-analyzer' },
  { name: 'Resume Builder', url: '/resume-builder' },
  { name: 'Settings', url: '/settings' },
];

const PLACEHOLDER_MARKERS = [
  'lorem ipsum', 'TODO', 'FIXME', 'John Doe', 'Jane Smith', 'test@test',
  'example.com', 'Coming soon', 'coming soon', 'N/A', 'undefined', 'null', 'NaN',
  'hardcoded', '—', 'No data', 'No results',
];

(async () => {
  if (!fs.existsSync('ui-audit/shots')) fs.mkdirSync('ui-audit/shots', { recursive: true });

  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  const findings = { login: null, routes: {} };

  // ---- shared per-page buffers ----
  const consoleBuf = [];
  const networkBuf = [];

  page.on('console', (msg) => {
    if (['error', 'warning', 'warn'].includes(msg.type())) {
      consoleBuf.push({ type: msg.type(), text: msg.text().slice(0, 600) });
    }
  });
  page.on('pageerror', (err) => {
    consoleBuf.push({ type: 'pageerror', text: String(err).slice(0, 800) });
  });

  // We capture all API responses. Async handler for body must be non-blocking.
  const responseHandlers = [];
  page.on('response', (resp) => {
    const url = resp.url();
    if (!/localhost:8000/.test(url) && !/localhost:5173/.test(url)) return;
    const req = resp.request();
    const entry = {
      url: url.replace(/https?:\/\/localhost:8000/, 'API').replace(/https?:\/\/localhost:5173/, 'FE'),
      method: req.method(),
      status: resp.status(),
      type: req.resourceType(),
    };
    // only fetch/xhr entries or errors
    if (resp.status() >= 400 || req.resourceType() === 'fetch' || req.resourceType() === 'xhr') {
      const p = resp.text().then((body) => {
        entry.body = body.slice(0, 1200);
        networkBuf.push(entry);
      }).catch(() => { networkBuf.push(entry); });
      responseHandlers.push(p);
    }
  });

  const snap = () => ({ console: [...consoleBuf], network: [...networkBuf] });
  const reset = () => { consoleBuf.length = 0; networkBuf.length = 0; };
  const screenshot = async (name) => {
    await page.screenshot({ path: `ui-audit/shots/${name}.png`, fullPage: true }).catch(() => {});
  };
  const bodyText = async () => (await page.evaluate(() => document.body.innerText).catch(() => '')).slice(0, 8000);
  const waitSettle = async () => {
    await page.waitForLoadState('networkidle', { timeout: 12000 }).catch(() => {});
    await page.waitForTimeout(2000);
    await Promise.allSettled(responseHandlers.splice(0));
  };

  // ======== LOGIN ========
  reset();
  await page.goto(BASE + '/login', { waitUntil: 'domcontentloaded' });
  await waitSettle();
  await screenshot('01-login');

  // Try to fill login
  let loginOk = false;
  try {
    await page.waitForSelector('input[type="email"]', { timeout: 10000 });
    await page.fill('input[type="email"]', EMAIL);
    await page.fill('input[type="password"]', PASSWORD);
    // try common submit selectors
    const submitSels = [
      'button[type="submit"]',
      'form button:last-of-type',
      'button:has-text("Sign in")',
      'button:has-text("Login")',
      'button:has-text("Log in")',
    ];
    for (const sel of submitSels) {
      const btn = await page.$(sel);
      if (btn) { await btn.click(); break; }
    }
    await page.waitForTimeout(3000);
    await page.waitForLoadState('networkidle', { timeout: 12000 }).catch(() => {});
    loginOk = !page.url().includes('/login');
  } catch (e) {
    console.error('Login step error:', e.message);
  }
  await Promise.allSettled(responseHandlers.splice(0));
  await screenshot('02-after-login');
  const loginData = snap();
  loginData.finalUrl = page.url();
  loginData.loginOk = loginOk;
  loginData.storage = await page.evaluate(() => ({
    keys: Object.keys(localStorage),
    hasToken: !!localStorage.getItem('token') || !!localStorage.getItem('access_token') || !!localStorage.getItem('authToken'),
  }));
  findings.login = loginData;
  console.log(`LOGIN: ok=${loginOk}, url=${page.url()}`);

  if (!loginOk) {
    // try to get whatever error text the page shows
    findings.login.pageText = await bodyText();
    await browser.close();
    fs.writeFileSync('ui-audit/ui-audit-data.json', JSON.stringify(findings, null, 2));
    console.log('Could not log in – aborting. Check ui-audit-data.json');
    process.exit(0);
  }

  // ======== PER-ROUTE AUDIT ========
  for (const route of ROUTES) {
    reset();
    const data = {};
    try {
      await page.goto(BASE + route.url, { waitUntil: 'domcontentloaded', timeout: 30000 });
      await waitSettle();

      data.finalUrl = page.url();
      data.redirected = data.finalUrl !== BASE + route.url;
      data.pageText = await bodyText();

      // placeholders / suspicious text
      data.placeholders = await page.evaluate((markers) => {
        const out = [];
        const seen = new Set();
        document.querySelectorAll('*').forEach((el) => {
          const t = (el.childNodes.length === 1 && el.childNodes[0].nodeType === 3)
            ? (el.textContent || '').trim() : '';
          if (!t || t.length > 400 || seen.has(t)) return;
          for (const m of markers) {
            if (t.toLowerCase().includes(m.toLowerCase())) {
              seen.add(t);
              out.push({ tag: el.tagName, cls: (el.className || '').toString().slice(0, 80), text: t.slice(0, 250), marker: m });
              break;
            }
          }
        });
        return out.slice(0, 25);
      }, PLACEHOLDER_MARKERS);

      // Loading skeletons still showing
      data.skeletons = await page.evaluate(() => {
        const els = document.querySelectorAll('[class*="skeleton"],[class*="animate-pulse"],[class*="loading"],[class*="spinner"],[role="status"][aria-live]');
        return Array.from(els).slice(0, 10).map((e) => ({
          tag: e.tagName,
          cls: (e.className || '').toString().slice(0, 100),
        }));
      });

      // Error boundaries / alerts
      data.errors = await page.evaluate(() => {
        const out = [];
        document.querySelectorAll('[class*="error"],[class*="alert"],[role="alert"],[class*="toast"]').forEach((e) => {
          const t = (e.innerText || '').trim().slice(0, 300);
          if (t) out.push({ tag: e.tagName, cls: (e.className || '').toString().slice(0, 80), text: t });
        });
        return out.slice(0, 15);
      });

      // Interactive element counts
      data.buttons = await page.evaluate(() => document.querySelectorAll('button').length);
      data.inputs = await page.evaluate(() => document.querySelectorAll('input, textarea, select').length);
      data.links = await page.evaluate(() => document.querySelectorAll('a[href]').length);

      // Topbar elements (from every page – captures if missing)
      data.topbar = await page.evaluate(() => {
        const sb = document.querySelector('[class*="topbar"],[class*="navbar"],[class*="header"],[class*="Topbar"],[class*="top-bar"]');
        if (!sb) return { found: false };
        return {
          found: true,
          html: sb.innerHTML.slice(0, 600),
          hasSearch: !!sb.querySelector('input'),
          hasNotif: !!sb.querySelector('[class*="bell"],[aria-label*="notif" i]'),
          hasAvatar: !!sb.querySelector('[class*="avatar"],[class*="Avatar"]'),
        };
      });

      await screenshot(`route-${route.name.replace(/ /g, '-')}`);
    } catch (e) {
      data.fatalError = e.message.slice(0, 500);
    }

    data.console = [...consoleBuf];
    data.network = [...networkBuf];
    findings.routes[route.name] = data;
    console.log(`${route.name}: errors=${consoleBuf.length}, net=${networkBuf.length}, skeletons=${(data.skeletons || []).length}, placeholders=${(data.placeholders || []).length}`);
  }

  // ======== TOPBAR DEEP DIVE (from Dashboard) ========
  reset();
  await page.goto(BASE + '/', { waitUntil: 'domcontentloaded' });
  await waitSettle();
  const topbarData = {};

  // Search
  try {
    const searchInput = await page.$('input[placeholder*="earch" i], [class*="search"] input, header input, nav input');
    if (searchInput) {
      await searchInput.click();
      await page.waitForTimeout(600);
      await page.keyboard.type('python');
      await page.waitForTimeout(1800);
      await screenshot('topbar-search-open');
      topbarData.search = { worked: true, bodyText: (await bodyText()).slice(0, 2000) };
      await page.keyboard.press('Escape');
    } else {
      topbarData.search = { worked: false, reason: 'input not found' };
    }
  } catch (e) { topbarData.search = { worked: false, error: e.message.slice(0, 200) }; }

  // Notifications
  try {
    const notifBtn = await page.$('[aria-label*="notif" i], button:has([data-lucide="bell"]), button:has(svg[class*="bell"])');
    if (notifBtn) {
      await notifBtn.click();
      await page.waitForTimeout(1000);
      await screenshot('topbar-notifications');
      topbarData.notifications = { worked: true, bodyText: (await bodyText()).slice(0, 2000) };
      await page.keyboard.press('Escape');
      await page.waitForTimeout(500);
    } else {
      // try finding bell SVG via evaluate
      const hasBell = await page.evaluate(() => !!document.querySelector('button svg'));
      topbarData.notifications = { worked: false, reason: 'bell button not found', hasSvgButtons: hasBell };
    }
  } catch (e) { topbarData.notifications = { worked: false, error: e.message.slice(0, 200) }; }

  // Profile / user menu
  try {
    const profileSels = [
      '[class*="user-menu"]',
      '[class*="UserMenu"]',
      '[class*="profile"]',
      'button:has([class*="avatar"])',
      'button[aria-haspopup="menu"]',
    ];
    let profileBtn = null;
    for (const sel of profileSels) {
      profileBtn = await page.$(sel);
      if (profileBtn) break;
    }
    if (!profileBtn) {
      // Last fallback: look for buttons in the topbar area
      profileBtn = await page.$('header button:last-of-type, nav button:last-of-type');
    }
    if (profileBtn) {
      await profileBtn.click();
      await page.waitForTimeout(1000);
      await screenshot('topbar-profile-menu');
      topbarData.profileMenu = { worked: true, bodyText: (await bodyText()).slice(0, 2000) };
      await page.keyboard.press('Escape');
    } else {
      topbarData.profileMenu = { worked: false, reason: 'profile button not found' };
    }
  } catch (e) { topbarData.profileMenu = { worked: false, error: e.message.slice(0, 200) }; }

  topbarData.console = [...consoleBuf];
  topbarData.network = [...networkBuf];
  findings.topbar = topbarData;

  // Done
  fs.writeFileSync('ui-audit/ui-audit-data.json', JSON.stringify(findings, null, 2));
  await browser.close();
  console.log('AUDIT COMPLETE — wrote ui-audit/ui-audit-data.json');
})().catch((e) => {
  console.error('FATAL', e);
  process.exit(1);
});

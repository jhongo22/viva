const http = require("http");
const fs = require("fs");
const path = require("path");
const { chromium } = require("C:/Users/jngonzalez/AppData/Roaming/npm/node_modules/@playwright/cli/node_modules/playwright-core");

const ROOT = "D:\\Jhongo\\COSAS DE GCRISK\\demos-autonomek\\noche-viva";
const SHOTS = path.join(ROOT, "_raw", "shots");
fs.mkdirSync(SHOTS, { recursive: true });

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".woff2": "font/woff2",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".webp": "image/webp",
  ".svg": "image/svg+xml",
  ".ico": "image/x-icon",
  ".webmanifest": "application/manifest+json",
  ".xml": "application/xml",
  ".txt": "text/plain",
};

function startServer() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const urlPath = (req.url || "/").split("?")[0];
      const rel = urlPath === "/" ? "index.html" : urlPath.replace(/^\/+/, "");
      const fullPath = path.join(ROOT, rel);
      if (!fullPath.startsWith(ROOT) || !fs.existsSync(fullPath) || fs.statSync(fullPath).isDirectory()) {
        res.writeHead(404);
        res.end("Not found");
        return;
      }
      const ext = path.extname(fullPath).toLowerCase();
      res.writeHead(200, { "Content-Type": MIME[ext] || "application/octet-stream" });
      fs.createReadStream(fullPath).pipe(res);
    });
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address();
      resolve({ server, url: `http://127.0.0.1:${addr.port}/` });
    });
  });
}

async function run() {
  const { server, url } = await startServer();
  const browser = await chromium.launch({
    executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
    headless: true,
    args: [
      "--enable-webgl",
      "--ignore-gpu-blocklist",
      "--use-gl=angle",
      "--use-angle=swiftshader",
    ],
  });

  const report = {
    consoleErrors: [],
    pageErrors: [],
    httpErrors: [],
    checks: {},
  };

  try {
    // 1. Desktop 1440x900
    const ctxD = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
    const page = await ctxD.newPage();

    page.on("console", (msg) => {
      if (msg.type() === "error") report.consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => report.pageErrors.push(String(err)));
    page.on("response", (res) => {
      if (res.status() >= 400) report.httpErrors.push({ url: res.url(), status: res.status() });
    });

    await page.goto(url, { waitUntil: "domcontentloaded" });
    // Frame 1: cream facade centered on sand stage
    await page.waitForTimeout(120);
    await page.screenshot({ path: path.join(SHOTS, "d-frame1-facade.png") });

    // Wait for 0.40s hold + 1.18s fan-out -> landed daylight street (F0)
    await page.waitForTimeout(2100);
    await page.screenshot({ path: path.join(SHOTS, "d-f0-day.png") });

    // Scroll hero keyframes: F1 Sunset (~35%), F2 Dusk (~68%), F3 Full Neon + Ledge (100%)
    const trackMax = await page.evaluate(() => {
      const t = document.getElementById("inicio");
      return t.offsetHeight - window.innerHeight;
    });
    await page.evaluate((y) => window.scrollTo(0, y), Math.round(trackMax * 0.35));
    await page.waitForTimeout(1100);
    await page.screenshot({ path: path.join(SHOTS, "d-f1-sunset.png") });

    await page.evaluate((y) => window.scrollTo(0, y), Math.round(trackMax * 0.68));
    await page.waitForTimeout(1100);
    await page.screenshot({ path: path.join(SHOTS, "d-f2-dusk.png") });

    // Scroll to bottom of hero track (full neon night + coral stone ledge + CALLE VIVA)
    await page.evaluate((y) => window.scrollTo(0, y), trackMax);
    await page.waitForTimeout(1200);
    await page.screenshot({ path: path.join(SHOTS, "d-f3-night-ledge.png") });

    // Lower sections: Plazuelas, Música filter, Mapa, Reservas, Footer
    await page.evaluate(() => document.getElementById("plazuelas").scrollIntoView());
    await page.waitForTimeout(500);
    await page.screenshot({ path: path.join(SHOTS, "d-plazuelas.png") });

    // Test Música filter button
    await page.click('.filter-btn[data-day="viernes"]');
    const visibleGigs = await page.evaluate(() =>
      Array.from(document.querySelectorAll("#gig-list .gig")).filter((g) => !g.hidden).length
    );

    // Test Interactive Map pin & screenshot
    await page.evaluate(() => document.getElementById("mapa").scrollIntoView());
    await page.waitForTimeout(400);
    await page.click('.pin-tab[data-pin="3"]');
    const mapTitle = await page.textContent("#map-title");
    await page.screenshot({ path: path.join(SHOTS, "d-mapa.png") });

    // Test Reservation Form
    await page.evaluate(() => document.getElementById("reservas").scrollIntoView());
    await page.waitForTimeout(300);
    await page.fill("#f-nombre", "Sofía Valdés");
    await page.fill("#f-email", "sofia@calleviva.co");
    await page.check("#f-privacidad");
    await page.click('#reservation-form button[type="submit"]');
    const formStatus = await page.textContent("#form-status");

    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(SHOTS, "d-footer.png") });

    const desktopMetrics = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      overflow: document.documentElement.scrollWidth > window.innerWidth,
      hasCanvas: !!document.querySelector("#layers canvas"),
      fontsLoaded: Array.from(document.fonts).map((f) => `${f.family}:${f.status}`),
    }));

    // Check policy & SEO routes HTTP 200
    const routes = {};
    for (const r of ["politica-privacidad.html", "terminos-condiciones.html", "politica-cookies.html", "robots.txt", "sitemap.xml", "site.webmanifest"]) {
      const res = await page.goto(url + r);
      routes[r] = res.status();
    }

    report.checks.desktop = { ...desktopMetrics, visibleGigs, mapTitle, formStatus, routes };
    await ctxD.close();

    // 2. Mobile 390x844
    const ctxM = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
    const mPage = await ctxM.newPage();
    mPage.on("console", (msg) => {
      if (msg.type() === "error") report.consoleErrors.push("[M] " + msg.text());
    });
    mPage.on("pageerror", (err) => report.pageErrors.push("[M] " + String(err)));

    await mPage.goto(url, { waitUntil: "domcontentloaded" });
    await mPage.waitForTimeout(120);
    await mPage.screenshot({ path: path.join(SHOTS, "m-frame1.png") });

    await mPage.waitForTimeout(2100);
    await mPage.screenshot({ path: path.join(SHOTS, "m-f0-day.png") });

    const mTrackMax = await mPage.evaluate(() => document.getElementById("inicio").offsetHeight - window.innerHeight);
    await mPage.evaluate((y) => window.scrollTo(0, y), mTrackMax);
    await mPage.waitForTimeout(1200);
    await mPage.screenshot({ path: path.join(SHOTS, "m-f3-night.png") });

    report.checks.mobile = await mPage.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      overflow: document.documentElement.scrollWidth > window.innerWidth,
    }));
    await ctxM.close();

    console.log(JSON.stringify(report, null, 2));
  } finally {
    await browser.close();
    server.close();
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});

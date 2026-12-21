import { chromium } from "playwright";

async function assertNoHorizontalOverflow(label) {
  const dimensions = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    document: document.documentElement.scrollWidth,
  }));
  if (dimensions.document > dimensions.viewport + 1) {
    throw new Error(`Horizontal overflow on ${label}: ${JSON.stringify(dimensions)}`);
  }
}

async function checkResponsiveRoute(path, label) {
  await page.goto(`http://127.0.0.1:5173${path}`, { waitUntil: "domcontentloaded" });
  await page.locator("body").waitFor();
  await assertNoHorizontalOverflow(label);
}

const browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
const page = await browser.newPage();
const pageErrors = [];
const failedRequests = [];
const apiResponses = [];
page.on("pageerror", (error) => pageErrors.push(error.message));
page.on("requestfailed", (request) => failedRequests.push({
  url: request.url(), error: request.failure()?.errorText,
}));
page.on("response", (response) => {
  if (response.url().includes("/api/v1/")) {
    apiResponses.push({ url: response.url(), status: response.status() });
  }
});

try {
  // Protected routes must redirect unauthenticated visitors to sign-in.
  await page.goto("http://127.0.0.1:5173/dashboard", { waitUntil: "domcontentloaded" });
  await page.waitForURL(/\/login(?:\?.*)?$/, { timeout: 10000 });

  await page.goto("http://127.0.0.1:5173/login", { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill("admin@clinic.app");
  await page.locator('input[type="password"]').fill("DemoAdmin!123");
  await page.locator('form button[type="submit"]').click();
  await page.waitForURL(/\/(dashboard|onboarding)(?:\?.*)?$/, { timeout: 30000 });
  if (!["/dashboard", "/onboarding"].includes(new URL(page.url()).pathname)) {
    const body = (await page.locator("body").innerText()).slice(0, 2000);
    throw new Error(JSON.stringify({
      message: "Login did not navigate to an authenticated route",
      url: page.url(),
      body,
      apiResponses,
      failedRequests,
      pageErrors,
    }));
  }

  if (page.url().includes("/onboarding")) {
    await page.getByLabel("Nombre de la clínica *").fill("Clinix Synthetic Acceptance Clinic");
    await page.getByLabel("Zona horaria *").fill("UTC");
    await page.getByRole("button", { name: "Finalizar configuración" }).click();
    await page.waitForURL(/\/dashboard(\?.*)?$/, { timeout: 30000 });
  }

  await page.goto("http://127.0.0.1:5173/clinic-invoices", { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Facturación clínica" }).waitFor({ timeout: 30000 });

  for (const width of [320, 360, 390, 430, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await assertNoHorizontalOverflow(`clinic invoices at ${width}px`);
  }

  await page.setViewportSize({ width: 360, height: 800 });
  const menuTrigger = page.getByRole("button", { name: "Open navigation menu" });
  await menuTrigger.click();
  await page.getByRole("dialog", { name: "Primary navigation" }).waitFor();
  if (await page.evaluate(() => document.body.style.overflow) !== "hidden") {
    throw new Error("Mobile navigation did not lock background scrolling");
  }
  await page.keyboard.press("Escape");
  await page.getByRole("dialog", { name: "Primary navigation" }).waitFor({ state: "detached" });
  await menuTrigger.waitFor();
  if (!(await menuTrigger.evaluate((element) => element === document.activeElement))) {
    throw new Error("Mobile navigation did not restore focus to its trigger");
  }
  if (await page.evaluate(() => document.body.style.overflow) === "hidden") {
    throw new Error("Mobile navigation did not restore background scrolling");
  }

  await page.goto("http://127.0.0.1:5173/dashboard", { waitUntil: "domcontentloaded" });
  for (const width of [320, 360, 390, 430, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await assertNoHorizontalOverflow(`dashboard at ${width}px`);
  }

  for (const route of ["/patients", "/appointments", "/calendar", "/inventory", "/medical-records", "/reports"]) {
    for (const width of [320, 390, 768, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      await checkResponsiveRoute(route, route + " at " + width + "px");
    }
  }

  await checkResponsiveRoute("/login", "login page");
  await checkResponsiveRoute("/", "public landing page");
  await page.setViewportSize({ width: 360, height: 800 });
  const publicMenu = page.locator('button[aria-controls="marketing-mobile-navigation"]');
  await publicMenu.click();
  if (await publicMenu.getAttribute("aria-expanded") !== "true") {
    throw new Error("Public mobile navigation did not open");
  }
  await page.locator("#marketing-mobile-navigation a[href=\"#pricing\"]").waitFor();
  await assertNoHorizontalOverflow("public navigation at 360px");
  await publicMenu.click();
  if (await publicMenu.getAttribute("aria-expanded") !== "false") {
    throw new Error("Public mobile navigation did not close");
  }
  const serverErrors = apiResponses.filter((response) => response.status >= 500);
  if (serverErrors.length) {
    throw new Error("API server errors during browser acceptance: " + JSON.stringify(serverErrors));
  }
  if (pageErrors.length) throw new Error("Browser runtime errors: " + pageErrors.join(" | "));
  console.log("Browser acceptance smoke passed: protected-route redirect, login, onboarding, billing, responsive overflow, mobile navigation and API error checks.");
} finally {
  await browser.close();
}

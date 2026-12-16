import { chromium } from "playwright";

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
  await page.goto("http://127.0.0.1:5173/login", { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill("admin@clinic.app");
  await page.locator('input[type="password"]').fill("DemoAdmin!123");
  await page.locator('form button[type="submit"]').click();
  await page.waitForTimeout(3000);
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
  if (pageErrors.length) throw new Error("Browser runtime errors: " + pageErrors.join(" | "));
  console.log("Browser acceptance smoke passed: login, onboarding gate and protected billing route.");
} finally {
  await browser.close();
}

import { chromium } from "playwright";

const browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
const page = await browser.newPage();
const pageErrors = [];
page.on("pageerror", (error) => pageErrors.push(error.message));

try {
  await page.goto("http://127.0.0.1:5173/login", { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill("admin@clinic.app");
  await page.locator('input[type="password"]').fill("DemoAdmin!123");
  await page.locator('form button[type="submit"]').click();
  await page.waitForURL(/\/(dashboard|onboarding)(\?.*)?$/, { timeout: 30000 });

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

import { test, expect } from "@playwright/test";
test("public entry, keyboard navigation and demo boundaries", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Skip to content" }),
  ).toBeFocused();
  await page.getByRole("link", { name: "Sign in" }).click();
  await page.getByLabel("Email").fill("synthetic@example.invalid");
  await page.getByLabel("Password", { exact: true }).fill("example-only");
  await page.getByRole("button", { name: "Show password" }).click();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("status")).toContainText(
    "No credentials were sent",
  );
  await page.getByText("Enter synthetic demo").click();
  await expect(
    page.getByRole("heading", { name: "Investigation overview" }),
  ).toBeVisible();
});
test("filters, comparison, verification and recovery", async ({ page }) => {
  await page.goto("/demo/reports");
  await page.getByLabel("Search").fill("nonexistent");
  await expect(page.getByText("No reports match")).toBeVisible();
  await page.getByLabel("Search").fill("RC-1048");
  await page.getByRole("link", { name: /RC-1048/ }).click();
  await page.getByText("Compare reports").click();
  await expect(page.getByText("Missing", { exact: true })).toBeVisible();
  await expect(page.getByText("89 / 100")).toBeVisible();
  await page.getByText("View verification").click();
  await page.getByLabel("What identifying detail").fill("Synthetic example");
  await page.getByText("Submit for demo review").click();
  await expect(page.getByText("Awaiting human review")).toBeVisible();
  await page.goto("/demo/recovery/MT-237");
  await expect(page.getByText("Collection complete")).toBeVisible();
});
test("report validation, image preview and local completion", async ({
  page,
}) => {
  await page.goto("/demo/reports/found/new");
  await page.getByText("Continue", { exact: true }).click();
  await expect(page.getByLabel("Item name")).toBeFocused();
  await page.getByLabel("Item name").fill("Fictional green bottle");
  await page.getByLabel("Category").selectOption("Drinkware");
  await page.getByLabel("Description").fill("A green bottle");
  await page.getByText("Continue", { exact: true }).click();
  await page.getByLabel("Approximate local").fill("2026-11-12T12:00");
  await page.getByLabel("Campus location").selectOption("West Hall");
  await page.getByText("Continue", { exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("needs at least one");
  const upload = page.getByLabel("Reference photos");
  await upload.setInputFiles({
    name: "example.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("sample"),
  });
  await expect(page.getByRole("alert")).toContainText("JPEG or PNG");
  await upload.setInputFiles({
    name: "synthetic.png",
    mimeType: "image/png",
    buffer: Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jX1sAAAAASUVORK5CYII=",
      "base64",
    ),
  });
  await expect(
    page.getByAltText("Local preview of synthetic.png"),
  ).toBeVisible();
  await page.getByText("Continue", { exact: true }).click();
  await page.getByText("Save demo report").click();
  await expect(
    page.getByRole("heading", { name: "Fictional green bottle" }),
  ).toBeVisible();
  await expect(
    page.getByText("Live processing is unavailable.", { exact: false }),
  ).toBeVisible();
});
test("reviewer presentation, modal keyboard and failed scanner", async ({
  page,
}) => {
  await page.goto("/demo/settings");
  await expect(page.getByRole("link", { name: "Reviewer desk" })).toHaveCount(
    0,
  );
  await page.getByText("Switch to reviewer demo").click();
  await page.getByText("Open reviewer desk").click();
  await expect(page.getByText("Pending claims")).toBeVisible();
  await page.getByRole("button", { name: "Workspace profile" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.goto("/demo/investigations/RC-1043");
  await page.getByText("Retry extraction").click();
  await expect(page.getByRole("status")).toContainText(
    "requires a connected evidence worker",
  );
});
test("loading, failure and retry at the service boundary", async ({ page }) => {
  await page.route("**/src/api/workspace.ts*", async (route) => {
    const res = await route.fetch();
    const source = await res.text();
    await route.fulfill({
      response: res,
      body: source.replace(
        /async read\(\)\s*\{/,
        'async read(){await new Promise(r=>setTimeout(r,400));if(!sessionStorage.retried){sessionStorage.retried="yes";throw Error("fixture read failed")}',
      ),
    });
  });
  await page.goto("/demo");
  await expect(page.getByRole("status")).toContainText("Loading");
  await expect(page.getByRole("alert")).toContainText("Workspace unavailable");
  await page.getByText("Retry", { exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Investigation overview" }),
  ).toBeVisible();
});
for (const width of [390, 768, 1024, 1440])
  test("rendered layout " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    for (const [name, path] of Object.entries({
      landing: "/",
      dashboard: "/demo",
      submission: "/demo/reports/lost/new",
      dossier: "/demo/investigations/RC-1048",
      comparison: "/demo/matches/MT-240",
    })) {
      await page.goto(path);
      await expect(page.locator("h1")).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBeTruthy();
      expect(
        await page
          .locator("img")
          .evaluateAll((imgs) =>
            imgs.every(
              (i) =>
                (i as HTMLImageElement).complete &&
                (i as HTMLImageElement).naturalWidth > 0,
            ),
          ),
      ).toBeTruthy();
      if (width === 1440 || width === 390)
        await page.screenshot({
          path: "test-results/screenshots/" + name + "-" + width + ".png",
          fullPage: true,
        });
    }
    if (width === 390) {
      await page.getByLabel("Open navigation").click();
      await page
        .getByRole("dialog")
        .getByRole("link", { name: "Overview" })
        .click();
      await expect(page.getByText("Investigation overview")).toBeVisible();
    }
    expect(errors).toEqual([]);
  });

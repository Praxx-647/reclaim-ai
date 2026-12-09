import { test, expect } from "@playwright/test";
test("student notification state, sidebar control and case filters", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/demo");
  await page.getByLabel("Toggle sidebar width").click();
  await expect(page.locator(".shell")).toHaveClass(/compact/);
  await page.getByLabel("Toggle sidebar width").click();
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Notifications" })
    .click();
  await page.getByRole("button", { name: "Mark as read" }).first().click();
  await expect(page.getByLabel("Notifications, 1 unread")).toBeVisible();
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "My reports" })
    .click();
  await page.getByLabel("Report type").selectOption("found");
  await expect(page.getByText("Pocket camera")).toBeVisible();
  await expect(page.getByText("Wireless earbuds", { exact: true })).toHaveCount(
    0,
  );
  await page.getByLabel("Status").selectOption("recovered");
  await expect(page.getByText("No reports match these filters.")).toBeVisible();
});
test("lost report can be saved without media and private proof stays out of the dossier", async ({
  page,
}) => {
  await page.goto("/demo/reports/lost/new");
  await page.getByLabel("Item name").fill("Sample red notebook");
  await page.getByLabel("Category").selectOption("Other");
  await page.getByLabel("Description").fill("Red paper cover");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Approximate local date").fill("2026-12-08T11:30");
  await page.getByLabel("Campus location").selectOption("North Library");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Private detail").fill("transient-test-marker");
  await page.getByText("Save demo report").click();
  await expect(page.getByRole("status")).toContainText("saved in this session");
  await expect(page.locator("body")).not.toContainText("transient-test-marker");
  await page.reload();
  await expect(
    page.getByText("Case unavailable in this workspace."),
  ).toBeVisible();
});
test("declined claims and confirmed pickup use separate read-only outcomes", async ({
  page,
}) => {
  await page.goto("/demo/claims/MT-236");
  await expect(page.getByText("Claim was declined")).toBeVisible();
  await expect(page.getByRole("link", { name: "Open recovery" })).toHaveCount(
    0,
  );
  await page.goto("/demo/recovery/MT-236");
  await expect(
    page.getByText("No authorized collection for this case."),
  ).toBeVisible();
  await page.goto("/demo/recovery/MT-237");
  await expect(page.getByText("confirmed", { exact: true })).toBeVisible();
});

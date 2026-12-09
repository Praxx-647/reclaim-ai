import { test, expect } from "@playwright/test";

test("hosted login, protected report list and detail, tab restoration and logout", async ({
  page,
}) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill(process.env.TEST_EMAIL!);
  await page.getByLabel("Password", { exact: true }).fill(process.env.TEST_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page.getByRole("heading", { name: "Synthetic owner" })).toBeVisible({
    timeout: 15000,
  });
  const reportLink = page.getByRole("link", {
    name: /Synthetic acceptance report/,
  });
  await expect(reportLink).toBeVisible();

  await reportLink.click();
  await expect(page).toHaveURL(/\/app\/reports\/[0-9a-f-]+$/);
  await expect(
    page.getByRole("heading", { name: "Synthetic acceptance report" }),
  ).toBeVisible({ timeout: 15000 });
  await expect(page.getByText("Revision 1")).toBeVisible();

  await page.getByRole("link", { name: /Back to workspace/ }).click();
  await expect(page).toHaveURL(/\/app$/);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Synthetic owner" })).toBeVisible({
    timeout: 15000,
  });

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/app");
  await expect(page).toHaveURL(/\/login$/);
});

import { expect, test } from "@playwright/test";
import { checkpoint } from "../evidence";
import { openEvent, seatNames } from "./_seats";
test("TC-02 an 11th seat can't be picked, and the page says why", async ({ page }) => {
  await openEvent(page);
  const names = await seatNames(page, 11);
  for (const name of names.slice(0, 10)) await page.getByRole("button", { name, exact: true }).click();
  await checkpoint(page, "10 seats");
  const eleventh = page.getByRole("button", { name: names[10], exact: true });
  if (await eleventh.isEnabled()) await eleventh.click();
  await checkpoint(page, "after trying an 11th");
  await expect(page.getByRole("button", { name: "Buy 10 seats" })).toBeVisible();
  await expect(page.getByText(/up to 10 seats/i).first()).toBeVisible();
});

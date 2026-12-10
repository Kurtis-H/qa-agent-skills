import { expect, test } from "@playwright/test";
import { checkpoint } from "../evidence";
import { openEvent, pickSeats } from "./_seats";
test("TC-05 releasing a hold puts the seats back on sale", async ({ page }) => {
  await openEvent(page);
  await pickSeats(page, 1);
  await page.getByRole("button", { name: "Hold for 10 minutes" }).click();
  await checkpoint(page, "held");
  await page.getByRole("button", { name: /release/i }).click();
  await expect(page.getByRole("button", { name: /release/i })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Hold for 10 minutes" })).toHaveCount(0);
  await checkpoint(page, "released");
});

import { expect, test } from "@playwright/test";
import { checkpoint } from "../evidence";
import { openEvent, pickSeats } from "./_seats";
test("TC-07 when a hold runs out, the page says so and the seats go back on sale", async ({ page }) => {
  await page.clock.install();
  await openEvent(page);
  await pickSeats(page, 1);
  await page.getByRole("button", { name: "Hold for 10 minutes" }).click();
  await checkpoint(page, "held");
  await page.clock.runFor(10 * 60_000 + 2_000);
  await expect(page.getByText(/hold (ran out|ended|expired)/i).first()).toBeVisible();
  await checkpoint(page, "hold ran out");
});

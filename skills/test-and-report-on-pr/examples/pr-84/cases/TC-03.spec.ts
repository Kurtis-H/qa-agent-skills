import { expect, test } from "@playwright/test";
import { checkpoint } from "../evidence";
import { openEvent, pickSeats } from "./_seats";
test("TC-03 holding seats starts a 10-minute countdown", async ({ page }) => {
  await openEvent(page);
  await pickSeats(page, 1);
  await page.getByRole("button", { name: "Hold for 10 minutes" }).click();
  await expect(page.getByText(/\b(10:00|9:5\d)\b/).first()).toBeVisible();
  await checkpoint(page, "held");
});

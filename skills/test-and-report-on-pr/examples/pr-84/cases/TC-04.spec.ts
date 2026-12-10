import { expect, test } from "@playwright/test";
import { checkpoint } from "../evidence";
import { available, openEvent, pickSeats } from "./_seats";
test("TC-04 the countdown keeps two-digit seconds", async ({ page }) => {
  // A paused clock, so the countdown moves only when the test moves it.
  await page.clock.install({ time: new Date("2026-12-10T11:59:00") });
  await openEvent(page);
  await expect(available(page).first()).toBeVisible(); // load the seat map before pausing time
  await page.clock.pauseAt(new Date("2026-12-10T12:00:00"));
  await pickSeats(page, 1);
  await page.getByRole("button", { name: "Hold for 10 minutes" }).click();
  await checkpoint(page, "held");
  await page.clock.runFor(55_000); // 9:05 left
  await checkpoint(page, "55 seconds in");
  await expect(page.getByText(/\b9:05\b/).first()).toBeVisible();
});

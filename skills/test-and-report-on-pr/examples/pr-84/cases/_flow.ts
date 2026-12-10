import { expect, type Page } from "@playwright/test";
import { checkpoint } from "../evidence";

export async function signIn(page: Page) {
  await page.goto("signin");
  await page.getByRole("button", { name: "use the demo account" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Upcoming events" })).toBeVisible();
}

export async function pickSeat(page: Page) {
  await signIn(page);
  await page.getByRole("link", { name: "Jazz at the Grand" }).click();
  await page.getByRole("button", { name: /^Seat B-\d+, \$/ }).first().click();
  await expect(page.getByRole("region", { name: "Payment" })).toBeVisible();
  await checkpoint(page, "seat picked");
}

export const field = (page: Page, label: string) => page.getByLabel(label, { exact: true });

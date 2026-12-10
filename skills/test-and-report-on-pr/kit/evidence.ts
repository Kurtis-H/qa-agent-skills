// A screenshot at a step that matters, saved with the case so the report shows it.
//   await checkpoint(page, "promo applied");
import { test, type Page } from "@playwright/test";

export async function checkpoint(page: Page, name: string) {
  const info = test.info();
  const path = info.outputPath(`${String(info.attachments.length).padStart(2, "0")}-${name.replace(/\W+/g, "-")}.png`);
  await page.screenshot({ path });
  await info.attach(name, { path, contentType: "image/png" });
}

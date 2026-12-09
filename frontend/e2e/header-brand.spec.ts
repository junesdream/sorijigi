import { expect, test, type Page } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { signIn } from "./helpers";

// The header: the name line is quiet (normal weight, a little lighter than the line under it, one
// faint cyan glow) and a little bigger; there is no tooltip over the logo; three fine rings pulse
// slowly outward from the 소리 seal (CSS only; none with reduced motion).

const nameLine = (page: Page) => page.locator('[data-testid="header-subtitle"]:visible span').first();
const lineBelow = (page: Page) => page.locator('[data-testid="header-subtitle"]:visible span').nth(1);
const waves = (page: Page) => page.locator('[data-testid="sound-waves"]:visible');

const css = (locator: ReturnType<typeof nameLine>, props: string[]) =>
  locator.evaluate((el, names) => {
    const style = getComputedStyle(el);
    return Object.fromEntries(names.map((name) => [name, style.getPropertyValue(name)]));
  }, props);

// The brightness (0..1) of a CSS colour, read from a pixel of a canvas (any colour syntax works).
const brightness = (locator: ReturnType<typeof nameLine>) =>
  locator.evaluate((el) => {
    const context = document.createElement("canvas").getContext("2d")!;
    context.fillStyle = getComputedStyle(el).color;
    context.fillRect(0, 0, 1, 1);
    const [red, green, blue] = context.getImageData(0, 0, 1, 1).data;
    return (0.2126 * red + 0.7152 * green + 0.0722 * blue) / 255;
  });

test("the name line is quiet: normal weight, a little lighter, one faint cyan glow", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  const name = await css(nameLine(page), ["font-weight", "font-size", "text-shadow", "background-image"]);
  const below = await css(lineBelow(page), ["font-weight", "font-size", "text-shadow"]);

  expect(name["font-weight"]).toBe(below["font-weight"]); // not bold: the weight of line 2
  expect(Number(name["font-weight"])).toBeLessThanOrEqual(400);
  expect(parseFloat(name["font-size"])).toBeGreaterThan(parseFloat(below["font-size"]));
  expect(name["background-image"]).toBe("none");

  // a little lighter than line 2, but far from white
  const [lighter, plain] = [await brightness(nameLine(page)), await brightness(lineBelow(page))];
  expect(lighter).toBeGreaterThan(plain);
  expect(lighter).toBeLessThan(plain + 0.2);
  expect(lighter).toBeLessThan(0.85);

  // one text-shadow, small, faint
  const layers = name["text-shadow"].match(/\d+px \d+px \d+px/g) ?? [];
  expect(layers).toHaveLength(1);
  expect(parseFloat(layers[0]!.split(" ")[2])).toBeLessThanOrEqual(8); // the blur
  const alpha = name["text-shadow"].match(/\/ ([\d.]+)\)/);
  expect(alpha, "a translucent colour").not.toBeNull();
  expect(parseFloat(alpha![1])).toBeLessThanOrEqual(0.5);
  expect(below["text-shadow"]).toBe("none"); // line 2 stays plain

  await expect(nameLine(page)).toHaveText("SORIJIGI (keeper of sound)");
  await expect(lineBelow(page)).toHaveText("AI Music Rights & Release Compliance Agent");
});

test("no tooltip over the logo: the line under it says what the name means", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  for (const target of [page.locator("main:visible h1"), waves(page)]) {
    await target.hover();
    await target.click(); // a tap on a phone opened the tooltip before
    await page.waitForTimeout(500); // longer than the old 150 ms delay
    await expect(page.getByRole("tooltip")).toHaveCount(0);
    await expect(page.getByText("sori = sound")).toHaveCount(0);
  }
  // the header is not a focus stop any more, and the pointer stays a pointer
  const row = page.locator("main:visible h1").locator("xpath=..");
  expect(await row.getAttribute("tabindex")).toBeNull();
  expect(await row.evaluate((el) => getComputedStyle(el).cursor)).not.toBe("help");
});

test("three rings pulse slowly out of the left seal, and only that one", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await expect(waves(page)).toHaveCount(1);
  const seal = (await waves(page).boundingBox())!;
  const title = (await page.locator("main:visible h1").boundingBox())!;
  expect(seal.x + seal.width).toBeLessThan(title.x); // the seal on the left of the title

  const rings = waves(page).locator(".sound-ring");
  await expect(rings).toHaveCount(3);
  const timing = await rings.evaluateAll((els) => els.map((el) => {
    const style = getComputedStyle(el);
    return {
      name: style.animationName, duration: style.animationDuration, delay: style.animationDelay,
      iterations: style.animationIterationCount, events: style.pointerEvents,
      states: el.getAnimations().map((animation) => animation.playState),
    };
  }));
  expect(timing.map((ring) => ring.delay)).toEqual(["0s", "1.5s", "3s"]); // one after the other
  for (const ring of timing) {
    expect(ring.name).toBe("sw-wave");
    expect(parseFloat(ring.duration)).toBeGreaterThanOrEqual(3); // slow
    expect(ring.iterations).toBe("infinite");
    expect(ring.events).toBe("none"); // never in the way of a click
    expect(ring.states).toEqual(["running"]);
  }
});

test("the rings are fine and faint, and there is no frame around the seal at rest", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  const rings = await waves(page).locator(".sound-ring").evaluateAll((els) => els.map((el) => {
    const animation = el.getAnimations()[0];
    animation.pause();
    const { delay, duration } = animation.effect!.getTiming();
    const at = (fraction: number) => {
      animation.currentTime = Number(delay) + Number(duration) * fraction;
      return Number(getComputedStyle(el).opacity);
    };
    const samples = Array.from({ length: 21 }, (_, i) => at(i / 20));
    return {
      border: parseFloat(getComputedStyle(el).borderTopWidth),
      start: samples[0], end: samples[20], peak: Math.max(...samples),
    };
  }));
  for (const ring of rings) {
    expect(ring.border).toBeLessThanOrEqual(1); // a hairline
    expect(ring.start).toBe(0); // it starts from nothing ...
    expect(ring.end).toBe(0); // ... and ends in nothing
    expect(ring.peak).toBeLessThanOrEqual(0.35); // and is never strong
    expect(ring.peak).toBeGreaterThan(0.1); // but can be seen
  }
});

test("the rings stay inside the screen and the page does not scroll sideways", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  const width = page.viewportSize()!.width;
  // the widest moment of each ring: the end of its animation
  const widest = await waves(page).locator(".sound-ring").evaluateAll((els) => els.map((el) => {
    const animation = el.getAnimations()[0];
    animation.pause();
    const timing = animation.effect!.getTiming();
    animation.currentTime = Number(timing.delay) + Number(timing.duration) - 1; // end of the 1st cycle
    return el.getBoundingClientRect().toJSON();
  }));
  for (const ring of widest) {
    expect(ring.x).toBeGreaterThanOrEqual(0);
    expect(ring.x + ring.width).toBeLessThanOrEqual(width);
  }
  const [scroll, client] = await page.evaluate(() => [
    document.documentElement.scrollWidth, document.documentElement.clientWidth,
  ]);
  expect(scroll).toBeLessThanOrEqual(client);
});

test("with reduced motion the rings are not drawn and the seal stays", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await setupFakeApi(page);
  await signIn(page);
  await expect(waves(page).locator("img")).toBeVisible();
  for (const ring of await waves(page).locator(".sound-ring").all()) {
    await expect(ring).toBeHidden();
    expect(await ring.evaluate((el) => el.getAnimations().length)).toBe(0);
  }
});

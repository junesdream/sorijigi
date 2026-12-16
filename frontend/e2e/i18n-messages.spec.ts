import { parse, TYPE, type MessageFormatElement } from "@formatjs/icu-messageformat-parser";
import { expect, test } from "@playwright/test";

import { LOCALES, flatten, load, namespaces } from "./i18n-helpers";

// No browser: the message files of the three languages are checked against each other.

// The arguments and rich-text tags a message needs, e.g. "{name}", "{count, plural}", "<b>".
function needs(elements: MessageFormatElement[], found = new Set<string>()): Set<string> {
  for (const el of elements) {
    if (el.type === TYPE.pound || el.type === TYPE.literal) continue;
    found.add(el.type === TYPE.tag ? `<${el.value}>` : el.value);
    if (el.type === TYPE.tag) needs(el.children, found);
    if (el.type === TYPE.plural || el.type === TYPE.select) {
      for (const option of Object.values(el.options)) needs(option.value, found);
    }
  }
  return found;
}

const english = Object.fromEntries(namespaces().map((ns) => [ns, flatten(load("en", ns))]));

for (const locale of LOCALES.filter((l) => l !== "en")) {
  test(`${locale}: every namespace has the keys of English and no others`, () => {
    for (const ns of namespaces()) {
      const texts = flatten(load(locale, ns));
      expect(Object.keys(texts).sort(), `${locale}/${ns}.json`).toEqual(
        Object.keys(english[ns]).sort(),
      );
    }
  });

  test(`${locale}: every text uses the same placeholders and tags as English`, () => {
    for (const ns of namespaces()) {
      const texts = flatten(load(locale, ns));
      for (const [key, text] of Object.entries(texts)) {
        const expected = [...needs(parse(english[ns][key]))].sort();
        expect([...needs(parse(text))].sort(), `${locale} ${ns}.${key}`).toEqual(expected);
      }
    }
  });

  test(`${locale}: most texts are translated, not copied from English`, () => {
    let same = 0;
    let total = 0;
    for (const ns of namespaces()) {
      const texts = flatten(load(locale, ns));
      for (const [key, text] of Object.entries(texts)) {
        total += 1;
        if (text === english[ns][key]) same += 1;
      }
    }
    // Names, units and a few short words stay the same (Suno, Spotify, "Pro", "Download").
    expect(same / total, `${same} of ${total} texts equal English`).toBeLessThan(0.1);
  });
}

for (const locale of LOCALES) {
  test(`${locale}: every text is a valid ICU message and none is empty`, () => {
    for (const ns of namespaces()) {
      for (const [key, text] of Object.entries(flatten(load(locale, ns)))) {
        expect(text.trim(), `${locale} ${ns}.${key}`).not.toBe("");
        expect(() => parse(text), `${locale} ${ns}.${key}`).not.toThrow();
      }
    }
  });
}

test("Korean plurals have only `other` (the language has no plural forms)", () => {
  for (const ns of namespaces()) {
    for (const [key, text] of Object.entries(flatten(load("ko", ns)))) {
      expect(text, `ko ${ns}.${key}`).not.toMatch(/\bone\s*\{/);
    }
  }
});

"use strict";
// Checks what a visitor says before anything leaves the browser.
const privacy = (() => {
  const PRIVATE =
    /@|\d(?:[ .-]*\d){5,}|\b(?:passcode|password|pin code|credit card (?:number|is)|social security)\b/i;
  // Words that may stand around a reference: "Hi, what is the status of my report 2562 3406?"
  const AROUND = new Set(
    (
      "a about again and check code for goes has have hello here hi i im is it its look me my no number of ok okay " +
      "on please reference report said say so sorry status sure thank thanks that thats the then there uh um up " +
      "update was well what whats yeah yes you"
    ).split(" "),
  );

  // After "say your eight digits" any words may stand around them, except these.
  const OTHER_NUMBER =
    /\b(?:phone|call|text|card|account|passport|license|licence|id|zip|mobile|cell|pass(?:word|code)|pin)\b/i;

  function isReference(text, asked = false) {
    const words = text
      .toLowerCase()
      .replace(/['’]/g, "")
      .split(/[^a-z0-9]+/)
      .filter(Boolean);
    const numbers = words.map((word) => /^\d+$/.test(word));
    const first = numbers.indexOf(true);
    if (first < 0) return false;
    const last = numbers.lastIndexOf(true);
    const digits = words
      .slice(first, last + 1)
      .filter((word) => !["and", "then"].includes(word))
      .join("");
    if (asked && /^\d{8}$/.test(digits)) return !OTHER_NUMBER.test(text);
    return (
      /^\d{1,8}$/.test(digits) &&
      words.every((word, i) => numbers[i] || AROUND.has(word))
    );
  }

  return { isPrivate: (text) => PRIVATE.test(text), isReference };
})();
if (typeof module !== "undefined") module.exports = privacy;

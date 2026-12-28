// Run with: node --test
const test = require("node:test");
const assert = require("node:assert");
const { isPrivate, isReference } = require("../web/privacy.js");

test("a reference may come with ordinary words around it", () => {
  for (const text of [
    "25623406",
    "2562 3406",
    "2562-3406",
    "2 5 6 2",
    "It’s 2562 3406.",
    "Sure, 25623406",
    "The number is 25623406, thank you",
    "Check my report 25623406",
    "What is the status of my report 2562 3406?",
    "Hi, my reference is 25623406",
  ])
    assert.ok(isReference(text), text);
});

test("other numbers are not references", () => {
  for (const text of [
    "",
    "check my report",
    "check my report 555 010 2030",
    "check my report 123-45-6789",
    "my status 555-010-2030",
    "my phone is 5550102030",
    "my password is 25623406",
    "call me at 25623406",
    "2562 or 3406 my report 11",
  ])
    assert.ok(!isReference(text), text);
});

test("the question about the reference allows any words around it", () => {
  for (const text of [
    "I'd like to check my report 14233018",
    "My ticket number is 1423 3018",
    "Can you check 2562 3406?",
    "2562 and then 3406",
    "I think it says 2 5 6 2 3 4 0 6",
  ])
    assert.ok(isReference(text, true), text);
  for (const text of [
    "my phone is 5550102030",
    "my password is 25623406",
    "call me at 25623406",
    "2562 on 3406 11",
    "I have one",
  ])
    assert.ok(!isReference(text, true), text);
});

test("private details never leave the browser", () => {
  for (const text of [
    "write to me@example.com",
    "my phone is 555-010-2030",
    "my password is tiger",
    "my credit card number is on it",
    "social security",
  ])
    assert.ok(isPrivate(text), text);
  for (const text of ["I left it on Line 2", "Bus 12, about 10 minutes ago", "my credit card"])
    assert.ok(!isPrivate(text), text);
});

test("ordinary requests with a reference reach the desk", () => {
  for (const line of [
    "Can you check 2562 3406",
    "I want to check on 2562 3406",
    "I'd like to check my report, 25623406",
    "Could you look up 2562 3406 please",
    "Any update on 2562 3406?",
    "what happened to 25623406",
  ])
    assert.ok(isReference(line), line);
  for (const line of [
    "Check my phone 2562 3406",
    "my account number is 25623406, any update",
    "I lost my bag, 2562 3406",
  ])
    assert.ok(!isReference(line), line);
});

test("a reference does not carry private words past the filter", () => {
  for (const text of [
    "Check my report 25623406, email me at alice@example.com",
    "alice@example.com, my reference is 2562 3406",
    "me@number 25623406",
    "report 25623406, my password is tiger",
    "My report is 25623406 and my social security is on it",
  ])
    for (const asked of [false, true]) {
      assert.ok(!isReference(text, asked), text);
      assert.ok(isPrivate(text), text);
    }
});

test("a telephone number is not a reference", () => {
  for (const text of [
    "My telephone number is 9123 4567",
    "check my cellphone number 91234567",
    "my landline is 9123 4567",
  ])
    for (const asked of [false, true]) assert.ok(!isReference(text, asked), text);
  assert.ok(isReference("I reported it by telephone, my reference is 25623406"));
});

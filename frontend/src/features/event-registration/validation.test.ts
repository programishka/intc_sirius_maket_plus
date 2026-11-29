import assert from "node:assert/strict";
import { it } from "node:test";
import { fieldError, type FieldName } from "./validation.ts";

it("проверяет все пять обязательных полей и граничные значения", () => {
  const valid = { firstName: "Анна-Мария", lastName: "О’Нил", email: "anna+forum@example.org",
    phone: "+7 (900) 123-45-67", category: "Представитель компании" };
  for (const name of Object.keys(valid) as FieldName[]) {
    assert.ok(fieldError(name, "   "));
    assert.ok(fieldError(name, "\uD800"));
    assert.equal(fieldError(name, "\uFEFF" + valid[name] + "\u00A0"), undefined);
    assert.equal(fieldError(name, " " + valid[name] + " "), undefined);
  }
  for (const name of ["firstName", "lastName", "category"] as const) {
    assert.equal(fieldError(name, "я".repeat(100)), undefined);
    assert.ok(fieldError(name, "я".repeat(101)));
  }
  for (const count of [6, 7, 15, 16]) {
    assert.equal(!fieldError("phone", "1".repeat(count)), count >= 7 && count <= 15);
  }
  for (const email of ["no-at", "a..b@test.org", "a@-bad.org", "a".repeat(249) + "@x.org"]) {
    assert.ok(fieldError("email", email));
  }
  assert.equal(fieldError("email", "a".repeat(248) + "@x.org"), undefined);
});

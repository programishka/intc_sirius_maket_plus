import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { canRegister, eventStateLine } from "./presentation.ts";

describe("eventStateLine", () => {
  it("ставит отмену выше переноса и регистрации", () => {
    assert.deepEqual(eventStateLine({ event_status: "Отменено", registration_status: "Открыта" }),
      { label: "Событие отменено", tone: "cancelled" });
  });

  it("ставит перенос выше статуса регистрации", () => {
    assert.deepEqual(eventStateLine({ event_status: "Перенесено", registration_status: "Закрыта" }),
      { label: "Событие перенесено", tone: "moved" });
  });

  it("иначе показывает статус регистрации", () => {
    assert.deepEqual(eventStateLine({ event_status: "Запланировано", registration_status: "Открыта" }),
      { label: "Регистрация открыта", tone: "open" });
    assert.deepEqual(eventStateLine({ event_status: "Запланировано", registration_status: "Скоро" }),
      { label: "Регистрация скоро", tone: "soon" });
    assert.deepEqual(eventStateLine({ event_status: "Завершено", registration_status: "Закрыта" }),
      { label: "Регистрация закрыта", tone: "closed" });
  });
});

describe("canRegister", () => {
  const open = { event_status: "Запланировано" as const, registration_status: "Открыта" as const, registration_url: "", is_demo: false };

  it("разрешает открытую регистрацию по HTTP(S)-ссылке", () => {
    assert.equal(canRegister({ ...open, registration_url: "https://example.org/reg" }), true);
    assert.equal(canRegister({ ...open, registration_url: "http://example.org/reg" }), true);
  });

  it("не разрешает недействительную ссылку у обычного события", () => {
    assert.equal(canRegister({ ...open, registration_url: "javascript:alert(1)" }), false);
    assert.equal(canRegister({ ...open, registration_url: "не ссылка" }), false);

  });

  it("разрешает форму сайта с пустой ссылкой для обычных и демособытий", () => {
    const demo = { ...open, is_demo: true };
    assert.equal(canRegister(open), true);
    assert.equal(canRegister(demo), true);
    assert.equal(canRegister({ ...open, event_status: "Перенесено" }), true);
    assert.equal(canRegister({ ...open, event_status: "Отменено" }), false);
    assert.equal(canRegister({ ...open, event_status: "Завершено" }), false);
  });

  it("не разрешает закрытую и скорую регистрацию даже со ссылкой", () => {
    const url = "https://example.org/reg";
    assert.equal(canRegister({ ...open, registration_status: "Закрыта", registration_url: url }), false);
    assert.equal(canRegister({ ...open, registration_status: "Скоро", registration_url: url }), false);
  });
});

import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { emptyEventFilter, eventFilterSearchParams, isFilterEmpty, parseEventFilter, selectedValueCount } from "./filter.ts";

const categories = ["tech", "business", "sport"].map(slug => ({ slug }));

describe("parseEventFilter", () => {
  it("читает все условия и собирает их обратно в том же виде", () => {
    const query = "category=tech&format=Онлайн&format=Гибрид&access=Для+всех&price=Платно&registration=Открыта"
      + "&type=Хакатон&status=Завершено&q=хакатон&from=2026-12-09&to=2026-12-23";
    const filter = parseEventFilter(new URLSearchParams(query), categories);
    assert.equal(filter.category, "tech");
    assert.deepEqual(filter.values.format, ["Онлайн", "Гибрид"]);
    assert.deepEqual(filter.values.access, ["Для всех"]);
    assert.equal(filter.q, "хакатон");
    assert.equal(filter.from, "2026-12-09");
    assert.equal(eventFilterSearchParams(filter).toString(), new URLSearchParams(query).toString());
    assert.equal(selectedValueCount(filter), 7);
  });

  it("принимает объект searchParams страницы", () => {
    const filter = parseEventFilter({ category: "business", price: ["Бесплатно", "Бесплатно"], q: undefined }, categories);
    assert.equal(filter.category, "business");
    assert.deepEqual(filter.values.price, ["Бесплатно"]);
    assert.equal(filter.q, "");
  });

  it("отбрасывает испорченные значения без ошибки", () => {
    const filter = parseEventFilter(new URLSearchParams(
      "category=culture&format=Оффлайн&registration=Да&status=Архив&from=2026-02-30&to=2026-13-01&q=" + "я".repeat(101),
    ), categories);
    assert.deepEqual(filter.values, emptyEventFilter.values);
    assert.equal(filter.category, undefined);
    assert.ok(isFilterEmpty(filter));
  });

  it("принимает новый код из справочника и сохраняет другие условия без справочника", () => {
    const params = new URLSearchParams("category=culture&format=Гибрид");
    const current = parseEventFilter(params, [...categories, { slug: "culture" }]);
    assert.equal(eventFilterSearchParams(current).toString(), params.toString());
    const fallback = parseEventFilter(params, []);
    assert.equal(fallback.category, undefined);
    assert.deepEqual(fallback.values.format, ["Гибрид"]);
  });

  it("отбрасывает обратный период и пустые значения, обрезает поиск", () => {
    const filter = parseEventFilter(new URLSearchParams("from=2026-12-10&to=2026-12-09&type=&q=%20Сириус%20"), categories);
    assert.equal(filter.from, undefined);
    assert.equal(filter.to, undefined);
    assert.deepEqual(filter.values.type, []);
    assert.equal(filter.q, "Сириус");
  });

  it("сохраняет крайние даты, которые принимает каталог", () => {
    const params = new URLSearchParams("from=0001-01-01&to=9999-12-31");
    assert.equal(eventFilterSearchParams(parseEventFilter(params, categories)).toString(), params.toString());
    assert.equal(parseEventFilter({ from: "0000-01-01" }, categories).from, undefined);
  });
});

describe("eventFilterSearchParams", () => {
  it("пишет ключи в стабильном порядке независимо от порядка во входе", () => {
    const filter = parseEventFilter(new URLSearchParams("to=2026-12-31&q=a&status=Отменено&category=sport&format=Офлайн"), categories);
    assert.equal([...eventFilterSearchParams(filter).keys()].join(","), "category,format,status,q,to");
  });
});

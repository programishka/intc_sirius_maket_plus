"""Тесты интерфейса очереди (tui.py) на пилоте Textual.

Запуск из корня репозитория:
  ./venv/bin/python -m unittest discover openspec/queue_mode/tests

Каждый тест работает во временном git-репозитории со своими openspec/changes/.
Без Textual тесты на пилоте пропускаются; проверка сообщения об установке работает всегда.
"""
import asyncio
import importlib.util
import subprocess
import sys
import unittest

import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from test_openspec_state import FIXTURE, QUEUE_DIR, TASKS, ChangesRepo, error_report, git_out, state

HAS_TEXTUAL = importlib.util.find_spec("textual") is not None
if HAS_TEXTUAL:
    from textual.widgets import Label, Markdown, TabbedContent

    import tui

SIZE = (160, 40)
REVIEW_TASKS = TASKS.replace("- [ ] 1.2", "- [x] 1.2")   # реализация сделана, идёт ревью


def rows(app, panel: str) -> list[str]:
    return [str(label.content) for label in app.query_one(f"#{panel}").query(Label)]


def tab_text(app, tab: str) -> str:
    return app.query_one(f"#{tab}-view").query_one(Markdown).source


def state_text(app, tab: str) -> str:
    return str(app.query_one(f"#{tab}-text").content)


async def settle(pilot) -> None:
    """Дождаться чтения вкладок состояния в рабочем потоке и его показа на экране."""
    await pilot.app.workers.wait_for_complete()
    await pilot.pause()


KEY_RESPONSE_S = 0.2   # клавиша «отзывается сразу»: результат на экране не позже этого


async def until(condition, timeout: float) -> bool:
    """Ждать условия, не дожидаясь простоя процесса (в отличие от pilot.pause)."""
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            return False
        await asyncio.sleep(0.005)
    return True


def executor_message(n: int, tokens: int = 1000) -> str:
    return json.dumps({"type": "assistant", "parent_tool_use_id": None,
                       "message": {"id": f"msg_test_{n}", "usage": {"input_tokens": tokens}, "content": []}}) + "\n"


class TextualMissingTest(unittest.TestCase):
    def test_install_command_is_printed(self):
        r = subprocess.run(
            [sys.executable, "-c",
             "import runpy, sys; sys.modules['textual'] = None; "
             f"runpy.run_path({str(QUEUE_DIR / 'tui.py')!r}, run_name='__main__')"],
            capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("./venv/bin/pip install -r openspec/queue_mode/requirements.txt", r.stderr)


@unittest.skipUnless(HAS_TEXTUAL, "нет Textual: ./venv/bin/pip install -r openspec/queue_mode/requirements.txt")
class TuiTest(ChangesRepo, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Отрисовка Textual дольше порога медленных шагов отладочного цикла тестов — без шума в выводе
        asyncio.get_running_loop().slow_callback_duration = 1

    def queue_with_group(self):
        self.change("openspec-tui-data", group="openspec-tui", archived=True)
        self.change("openspec-tui-shell", status="in_progress", group="openspec-tui", depends_on=["openspec-tui-data"])
        self.change("aaa-ready")
        self.change("bbb-ready", priority=5)
        self.change("zzz-draft", status="draft")
        self.change("writing-draft", status="draft", committed=False)

    async def test_panels_order_and_labels(self):
        self.change("older", archived=True)
        (state.ARCHIVE / "2026-10-01-older").rename(state.ARCHIVE / "2026-09-01-older")
        self.queue_with_group()
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.pause()
            changes = rows(pilot.app, "changes")
            self.assertEqual([r.split("\n")[0] for r in changes],
                             ["openspec-tui-shell", "bbb-ready", "aaa-ready", "writing-draft", "zzz-draft"])
            self.assertIn("в работе · openspec-tui 2/2 · 25%", changes[0])
            self.assertIn("draft, пишется", changes[3])
            archive = rows(pilot.app, "archive")
            self.assertEqual([r.split("\n")[0] for r in archive], ["openspec-tui-data", "older"])
            self.assertIn("2026-10-01 · openspec-tui 1/2", archive[0])
            queue = str(pilot.app.query_one("#queue").content)
            self.assertIn("не запущена", queue)
            self.assertIn("Следующий: bbb-ready", queue)

    async def test_document_tabs_and_missing_file(self):
        folder = self.change("work")
        (folder / "proposal.md").write_text("# Proposal\n\nЗачем это нужно\n", encoding="utf-8")
        (folder / "specs/openspec-tui").mkdir(parents=True)
        (folder / "specs/openspec-tui/spec.md").write_text("## ADDED Requirements\n", encoding="utf-8")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.pause()
            self.assertIn("Зачем это нужно", tab_text(pilot.app, "proposal"))
            await pilot.press("2")
            await pilot.pause()
            self.assertEqual(tab_text(pilot.app, "design"), "нет файла")
            await pilot.press("3")
            await pilot.pause()
            self.assertIn("1.2 сделать экран", tab_text(pilot.app, "tasks"))
            await pilot.press("4")
            await pilot.pause()
            self.assertIn("specs/openspec-tui/spec.md", tab_text(pilot.app, "specs"))
            self.assertIn("ADDED Requirements", tab_text(pilot.app, "specs"))

    async def test_keyboard_only_archive_tasks(self):
        self.change("active-one")
        self.change("first-done", archived=True, tasks="# Tasks\n\n## 1. Сделано\n\n- [x] 1.1 задача архива\n")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.pause()
            await pilot.press("a", "3")
            await pilot.pause()
            self.assertEqual(pilot.app.focused.id, "archive")
            self.assertEqual(pilot.app.query_one("#docs", TabbedContent).active, "tasks")
            self.assertIn("задача архива", tab_text(pilot.app, "tasks"))
            self.assertEqual(hint_labels(pilot.app)[-2:], ["помощь", "выход"])
            await pilot.press("d")
            self.assertEqual(pilot.app.focused.id, "tasks-view")
            await pilot.press("q")
        self.assertFalse(pilot.app.is_running)

    async def test_refresh_keeps_selection_tab_and_scroll(self):
        long_tasks = "# Tasks\n\n## 1. Много\n\n" + "".join(f"- [ ] 1.{n} задача {n}\n" for n in range(1, 120))
        self.change("aaa", tasks=long_tasks)
        folder = self.change("bbb", status="draft", tasks=long_tasks)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.pause()
            await pilot.press("down", "3", "d", "pagedown")
            await pilot.pause()
            view = pilot.app.query_one("#tasks-view")
            scrolled = view.scroll_y
            self.assertGreater(scrolled, 0)
            self.assertEqual(pilot.app.selected, "bbb")
            # Очередь берёт bbb в работу: он переезжает наверх списка
            (folder / "meta.yaml").write_text("status: in_progress\npriority: 100\ndepends_on: []\n", encoding="utf-8")
            await pilot.pause(tui.REFRESH_S + 0.5)
            changes = rows(pilot.app, "changes")
            self.assertTrue(changes[0].startswith("bbb\n  в работе"))
            self.assertEqual(pilot.app.selected, "bbb")
            self.assertEqual(pilot.app.query_one("#docs", TabbedContent).active, "tasks")
            self.assertEqual(view.scroll_y, scrolled)
            # Очередь архивирует bbb: выбор, документ и прокрутка остаются при нём
            folder.rename(state.ARCHIVE / "2026-10-25-bbb")
            await pilot.pause(tui.REFRESH_S + 0.5)
            self.assertEqual(pilot.app.selected, "bbb")
            self.assertIn("задача 119", tab_text(pilot.app, "tasks"))
            self.assertEqual(view.scroll_y, scrolled)
            self.assertTrue(rows(pilot.app, "archive")[0].startswith("bbb\n"))

    async def test_scroll_returns_to_its_own_change(self):
        long_tasks = "# Tasks\n\n## 1. Много\n\n" + "".join(f"- [ ] 1.{n} задача {n}\n" for n in range(1, 120))
        for cid in ("aaa", "bbb", "ccc"):
            self.change(cid, tasks=long_tasks)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.pause()
            await pilot.press("3", "d", "pagedown", "2", "c", "down", "down", "up", "3")
            await pilot.pause()
            self.assertEqual(pilot.app.selected, "bbb")
            self.assertEqual(pilot.app.query_one("#tasks-view").scroll_y, 0)

    async def test_archive_rows_open_their_own_folder(self):
        (self.change("tui-state", archived=True) / "tasks.md").unlink()
        (state.ARCHIVE / "2026-10-01-tui-state").rename(state.ARCHIVE / "2026-10-20-tui-state")
        self.change("openspec-tui-state", archived=True)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.pause()
            archive = rows(pilot.app, "archive")
            self.assertEqual(archive[0], "tui-state\n  2026-10-20 · —")
            await pilot.press("a", "3")
            await pilot.pause()
            self.assertEqual(tab_text(pilot.app, "tasks"), "нет файла")

    async def test_first_change_in_empty_list_is_selected(self):
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.pause()
            self.assertIsNone(pilot.app.selected)
            folder = self.change("new")
            (folder / "proposal.md").write_text("# Proposal\n\nНовый change\n", encoding="utf-8")
            await pilot.pause(tui.REFRESH_S + 0.5)
            self.assertEqual(pilot.app.selected, "new")
            self.assertIn("Новый change", tab_text(pilot.app, "proposal"))

    async def test_markup_in_yaml_error_does_not_crash(self):
        folder = self.change("work")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.pause()
            (folder / "meta.yaml").write_text("depends_on: [/] x: [\n", encoding="utf-8")
            await pilot.pause(tui.REFRESH_S + 0.5)
            self.assertTrue(pilot.app.is_running)
            self.assertIn("обновление пропущено", str(pilot.app.query_one("#queue").content))

    async def test_broken_meta_skips_refresh(self):
        folder = self.change("work")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.pause()
            (folder / "meta.yaml").write_text("status: [\n", encoding="utf-8")
            await pilot.pause(tui.REFRESH_S + 0.5)
            self.assertTrue(pilot.app.is_running)
            self.assertIn("обновление пропущено", str(pilot.app.query_one("#queue").content))
            (folder / "meta.yaml").write_text("status: ready\n", encoding="utf-8")
            await pilot.pause(tui.REFRESH_S + 0.5)
            self.assertIn("Фоновая очередь", str(pilot.app.query_one("#queue").content))

    async def test_browsing_leaves_no_traces(self):
        self.queue_with_group()
        self.commit()
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.pause()
            for keys in (("c", "down", "down"), ("a",), ("tab", "tab")):
                await pilot.press(*keys)
                for tab in "123456789":
                    await pilot.press(tab, "d", "pagedown")
                    await pilot.pause()
            await pilot.pause(tui.REFRESH_S + 0.5)
            await pilot.press("q")
        status = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, check=True).stdout
        self.assertEqual(status, "")


@unittest.skipUnless(HAS_TEXTUAL, "нет Textual: ./venv/bin/pip install -r openspec/queue_mode/requirements.txt")
class StateTabsTest(ChangesRepo, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        asyncio.get_running_loop().slow_callback_duration = 1
        state.LOGS.mkdir()
        state.AGENTS.mkdir(parents=True)
        (state.AGENTS / "openspec-reviewer.md").write_text(
            "---\nname: openspec-reviewer\nmodel: opus\neffort: high\n---\n", encoding="utf-8")

    def reviewing_change(self, cid: str = "work"):
        """Change в работе во 2-м круге ревью: поток исполнителя оборван на запуске ревьюера."""
        folder = self.change(cid, status="in_progress", tasks=REVIEW_TASKS)
        (folder / "review.md").write_text("## Круг 1 — есть критичные\n", encoding="utf-8")
        lines = FIXTURE.read_text(encoding="utf-8").splitlines(keepends=True)
        started = next(i for i, l in enumerate(lines) if '"task_started"' in l and "openspec-reviewer" in l)
        stream = state.LOGS / f"{cid}.1-medium.jsonl"
        stream.write_text("".join(lines[:started + 1]), encoding="utf-8")
        return folder, stream

    async def test_progress_during_review(self):
        _, stream = self.reviewing_change()
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.press("5")
            await settle(pilot)
            text = state_text(pilot.app, "progress")
            self.assertIn("Этап:       Ревью: круг 2", text)
            self.assertIn("идёт openspec-reviewer (high)", text)
            self.assertIn("1-я claude-opus-5-5 · medium — идёт", text)
            self.assertIn("исполнитель 301.5k (из них чтение кэша 92%)", text)
            self.assertIn("Задачи:     2/4", text)
            self.assertEqual(pilot.app.query_one("#progress-bar").percentage, 0.5)
            with open(stream, "a", encoding="utf-8") as f:
                f.write(executor_message(1))
            await pilot.pause(tui.REFRESH_S + 0.5)
            await settle(pilot)
            self.assertIn("исполнитель 302.5k", state_text(pilot.app, "progress"))

    async def test_errors_newest_first_and_both_open(self):
        self.change("calm")
        folder = self.change("broken", status="failed")
        error_report(folder, "2026-10-24_10-00-00", "сессия оборвалась")
        error_report(folder, "2026-10-25_09-30-00", "не прошли проверки проекта")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.press("6")
            await settle(pilot)
            self.assertEqual(pilot.app.selected, "broken")
            reports = rows(pilot.app, "errors-view")
            self.assertEqual(reports, ["2026-10-25_09-30-00 · не прошли проверки проекта",
                                       "2026-10-24_10-00-00 · сессия оборвалась"])
            self.assertIn("Причина: не прошли проверки проекта", state_text(pilot.app, "errors"))
            await pilot.press("d", "down")
            await pilot.pause()
            self.assertIn("Причина: сессия оборвалась", state_text(pilot.app, "errors"))
            await pilot.press("c", "down")
            await settle(pilot)
            self.assertEqual(pilot.app.selected, "calm")
            self.assertEqual(state_text(pilot.app, "errors"), "ошибок нет")
            self.assertFalse(pilot.app.query_one("#errors-view").display)

    async def test_relations_of_third_part(self):
        self.change("openspec-tui-queue-spec", group="openspec-tui", archived=True)
        self.change("openspec-tui-shell", status="in_progress", group="openspec-tui",
                    depends_on=["openspec-tui-queue-spec"])
        self.change("openspec-tui-state", group="openspec-tui", depends_on=["openspec-tui-shell"], priority=1)
        self.change("openspec-tui-actions", group="openspec-tui", depends_on=["openspec-tui-state"])
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.press("7", "down")
            await settle(pilot)
            self.assertEqual(pilot.app.selected, "openspec-tui-state")
            text = state_text(pilot.app, "relations")
            self.assertIn("зависит от openspec-tui-shell — в работе", text)
            self.assertIn("ждёт его openspec-tui-actions — ждёт (ready)", text)
            self.assertIn("группа openspec-tui — частей 4:", text)
            self.assertIn("  1. openspec-tui-queue-spec — в архиве", text)
            self.assertIn("▶ 3. openspec-tui-state", text)
            self.assertNotIn("отменённого", text)

    async def test_relations_warn_about_cancelled(self):
        self.change("gone", status="cancelled")
        self.change("after", depends_on=["gone"], priority=1)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.press("7")
            await settle(pilot)
            self.assertIn("⚠ зависит от отменённого: gone", state_text(pilot.app, "relations"))

    async def test_spending_of_archived_retry(self):
        self.change("active-one")
        folder = self.change("retried", archived=True)
        session = {"model": "opus", "finished": "2026-10-01T10:00:00", "turns": 10, "executor_cache_read": 0}
        (folder / "stats.json").write_text(json.dumps({"change": "retried", "outcome": "archived", "tasks": "4/4",
                                                       "review_rounds": 2, "sessions": [
            {**session, "effort": "medium", "duration_s": 600, "cost_usd": 1.5, "executor_tokens": 900000,
             "subagents": [], "error": True},
            {**session, "effort": "medium", "duration_s": 300, "cost_usd": 0.75, "executor_tokens": 400000,
             "subagents": [{"type": "openspec-reviewer", "tokens": 60000}], "error": True},
            {**session, "effort": "high", "duration_s": 1200, "cost_usd": 2.25, "executor_tokens": 1200000,
             "subagents": [{"type": "openspec-reviewer", "tokens": 70000}], "error": False}]}), encoding="utf-8")
        report = subprocess.run([sys.executable, str(QUEUE_DIR / "stats.py"), "report"],
                                capture_output=True, text=True, check=True).stdout
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.press("a", "8")
            await settle(pilot)
            self.assertEqual(pilot.app.selected, "retried")
            text = state_text(pilot.app, "spending")
            self.assertIn("1. opus · medium · 10 мин · исполнитель 900.0k · субагенты 0 · $1.50 · неудача", text)
            self.assertIn("2. opus · medium · 5 мин · исполнитель 400.0k · субагенты 60.0k · $0.75 · неудача", text)
            self.assertIn("3. opus · high · 20 мин · исполнитель 1.200M · субагенты 70.0k · $2.25\n", text)
            self.assertIn("Итог: archived · сессий 3", text)
            self.assertIn("$4.50", text)
            # Сводка архива — те же строки, что печатает make openspec_stats
            self.assertTrue(text.endswith(report.rstrip("\n")))

    async def test_read_error_is_shown_in_every_state_tab(self):
        folder = self.change("work")
        (folder / "stats.json").write_text('{"change": "work", "sess', encoding="utf-8")   # очередь пишет файл
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.press("8")
            await settle(pilot)
            for tab in ("progress", "relations", "spending", "errors"):
                self.assertIn("обновление пропущено", state_text(pilot.app, tab))
            (folder / "stats.json").write_text('{"change": "work", "sessions": []}', encoding="utf-8")
            await pilot.pause(tui.REFRESH_S + 0.5)
            await settle(pilot)
            self.assertIn("Записанных сессий нет", state_text(pilot.app, "spending"))
            self.assertEqual(state_text(pilot.app, "errors"), "ошибок нет")

    async def test_queue_log_follows_rotation(self):
        log = state.LOGS / "queue.log"
        log.write_text("06:00:00 очередь запущена\n", encoding="utf-8")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.press("9")
            await settle(pilot)
            view = pilot.app.query_one("#log-view")
            self.assertEqual(list(view.lines), ["06:00:00 очередь запущена"])
            with open(log, "a", encoding="utf-8") as f:
                f.write("06:00:30 === Берём в работу: work ===\n")
            log.rename(state.LOGS / "queue.log.1")   # так ротирует rotate_log.py
            log.write_text("06:01:00 после ротации\n", encoding="utf-8")
            await pilot.pause(tui.REFRESH_S + 0.5)
            await settle(pilot)
            self.assertEqual(list(view.lines), ["06:00:00 очередь запущена", "06:00:30 === Берём в работу: work ===",
                                                "06:01:00 после ротации"])
            self.assertEqual(view.scroll_y, view.max_scroll_y)

    async def test_big_stream_does_not_block_keys(self):
        # Поток сессии дорастает до ~50 МБ: его чтение идёт в рабочем потоке, клавиши отвечают сразу
        self.change("calm", status="draft")
        _, stream = self.reviewing_change("work")
        line = executor_message(0)
        big = "".join(executor_message(n) for n in range(1, 50 * 1024 * 1024 // len(line)))
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await pilot.press("5")
            await settle(pilot)
            with open(stream, "a", encoding="utf-8") as f:
                f.write(big)
            self.assertGreater(stream.stat().st_size, 50 * 1024 * 1024)
            app = pilot.app
            self.assertTrue(await until(lambda: app.reading, tui.REFRESH_S + 1))
            # pilot.press ждёт, пока процесс перестанет нагружать процессор, — то есть конца чтения;
            # поэтому клавиша посылается напрямую, а меряется время до её результата на экране
            docs = app.query_one("#docs", TabbedContent)
            measured = 0
            for key, done in (("2", lambda: docs.active == "design"), ("1", lambda: docs.active == "proposal"),
                              ("down", lambda: app.selected == "calm"), ("up", lambda: app.selected == "work")):
                if not app.reading:   # быстрая машина дочитала раньше: клавиши без чтения рядом ничего не проверяют
                    break
                app.simulate_key(key)
                self.assertTrue(await until(done, KEY_RESPONSE_S), f"клавиша {key} не ответила за {KEY_RESPONSE_S} с")
                measured += 1
            self.assertGreater(measured, 0)
            await settle(pilot)
            if app.selected != "work":
                await pilot.press("up")
                await settle(pilot)
            first = state_text(app, "progress")
            self.assertIn("Этап:       Ревью: круг 2", first)
            # После первого чтения обновление дочитывает только новое и успевает за цикл экрана
            with open(stream, "a", encoding="utf-8") as f:
                f.write(executor_message(10 ** 9, tokens=2_000_000))
            self.assertTrue(await until(lambda: state_text(app, "progress") != first, tui.REFRESH_S + 0.5))


def hint_labels(app) -> list[str]:
    return [label for _, label, _ in app.query_one("#keys").hints]


def hint_lines(app) -> list[str]:
    keys = app.query_one("#keys")
    return ["".join(seg.text for seg in keys.render_line(y)).strip() for y in range(keys.size.height)]


def banner_line(app) -> str:
    return "".join(seg.text for seg in app.query_one("#banner").render_line(0)).strip()


def banner_colors(app) -> dict[str, str]:
    """Выделенные участки индикатора и их цвет по теме: success (зелёный) или error (красный)."""
    colors = {app.theme_variables[f"text-{name}"].lower(): name for name in ("success", "error")}
    found = {}
    for seg in app.query_one("#banner").render_line(0):
        color = seg.style.color.triplet.hex.lower() if seg.style and seg.style.color and seg.style.color.triplet else None
        if seg.style and seg.style.bold and color in colors:
            found[seg.text] = colors[color]
    return found


def status_line(app) -> str:
    return str(app.query_one("#status-line").content)


def fake_command(folder: Path, name: str, output: str = "") -> Path:
    """Подставной make, open или редактор: дописывает свои аргументы в <имя>.calls и печатает output."""
    calls = folder / f"{name}.calls"
    script = folder / name
    script.write_text(f'#!/bin/sh\necho "$@" >> "{calls}"\nprintf "%s" "{output}"\n', encoding="utf-8")
    script.chmod(0o755)
    return calls


def calls_of(calls: Path) -> list[str]:
    return calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []


class ActionsBase(ChangesRepo, unittest.IsolatedAsyncioTestCase):
    """Общее для тестов действий: git-пользователь, подставные команды в PATH, act и запросы подтверждения.
    Своих тестов нет — наследники не запускают чужие тесты второй раз."""

    async def asyncSetUp(self):
        asyncio.get_running_loop().slow_callback_duration = 1
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@t")
        state.LOGS.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        env = mock.patch.dict(os.environ, {"PATH": f"{self.bin}:{os.environ['PATH']}"})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("EDITOR", None)

    async def act(self, pilot, *keys) -> None:
        await pilot.press(*keys)
        await settle(pilot)
        await settle(pilot)   # итог действия перечитывает состояние ещё раз

    def approval_request(self, request_id: str, change: str, command: str, waited_s: int,
                         tool: str = "Bash", tool_input: dict | None = None) -> None:
        folder = state.LOGS / "approvals"
        folder.mkdir(exist_ok=True)
        created = (datetime.now() - timedelta(seconds=waited_s)).isoformat(timespec="seconds")
        (folder / f"{request_id}.json").write_text(json.dumps({
            "id": request_id, "change": change, "created": created,
            "tool_name": tool, "input": tool_input or {"command": command}}, ensure_ascii=False), encoding="utf-8")

@unittest.skipUnless(HAS_TEXTUAL, "нет Textual: ./venv/bin/pip install -r openspec/queue_mode/requirements.txt")
class ActionsTest(ActionsBase):
    """Клавиши действий: статус и приоритет с узким коммитом, очередь, редактор, подтверждения."""

    async def test_status_menu_commits_or_explains(self):
        self.change("writing", status="draft")
        self.change("idea", status="draft", priority=1)
        self.change("busy", status="in_progress", priority=2)
        (state.CHANGES / "writing/proposal.md").write_text("# Proposal\n", encoding="utf-8")
        commits = int(git_out("rev-list", "--count", "HEAD"))
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            self.assertEqual([r.split("\n")[0] for r in rows(pilot.app, "changes")], ["busy", "writing", "idea"])
            await self.act(pilot, "x")
            self.assertNotIsInstance(pilot.app.screen, tui.StatusScreen)
            self.assertIn("статус снимается остановкой очереди", status_line(pilot.app))
            await self.act(pilot, "down", "x")
            self.assertEqual(pilot.app.selected, "writing")
            menu = pilot.app.screen
            self.assertIsInstance(menu, tui.StatusScreen)
            self.assertIn("proposal.md", str(menu.query_one("#blocking").content))
            self.assertFalse(menu.query("#commit"))
            self.assertEqual(hint_labels(pilot.app), ["отмена"])
            await self.act(pilot, "r")   # по привычке: раньше r ставила «в работу»
            self.assertTrue(pilot.app.is_running)
            self.assertIs(pilot.app.screen, menu)
            await self.act(pilot, "escape")
            await self.act(pilot, "down", "x")
            self.assertEqual(pilot.app.selected, "idea")
            menu = pilot.app.screen
            options = menu.query_one("#choices")
            self.assertEqual([options.get_option_at_index(i).id for i in range(options.option_count)],
                             ["ready", "postponed", "cancelled"])
            self.assertEqual(hint_labels(pilot.app), ["в работу", "отложить", "отменить", "отмена"])
            await self.act(pilot, "c")
            preview = str(menu.query_one("#commit-preview").content)
            self.assertIn("openspec/changes/idea/meta.yaml", preview)
            self.assertIn("chore(openspec): idea — отменён", preview)
            self.assertIn("без push", preview)
            await self.act(pilot, "escape")   # передумал
            self.assertEqual(int(git_out("rev-list", "--count", "HEAD")), commits)
            self.assertIn("status: draft", (state.CHANGES / "idea/meta.yaml").read_text(encoding="utf-8"))
            await self.act(pilot, "x", "r", "enter")
            commit = git_out("rev-parse", "--short", "HEAD").strip()
            self.assertEqual(status_line(pilot.app), f"✓ {commit} chore(openspec): idea — в работу")
            self.assertEqual(git_out("show", "--name-only", "--format=", "HEAD").split(), ["openspec/changes/idea/meta.yaml"])
            self.assertIn("idea\n  ready", "\n".join(rows(pilot.app, "changes")))
            self.change("done", archived=True)
            await pilot.pause(tui.REFRESH_S + 0.5)
            await self.act(pilot, "a", "x")
            self.assertEqual(pilot.app.selected, "done")
            self.assertIn("только у активного change", status_line(pilot.app))

    async def test_failed_change_returns_to_work(self):
        self.change("broken")
        state.write_meta_field("broken", "status", "failed")   # так пишет очередь: без коммита
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            await self.act(pilot, "x", "r")
            preview = str(pilot.app.screen.query_one("#commit-preview").content)
            self.assertIn("войдёт и незакоммиченная правка meta.yaml", preview)
            self.assertIn("+status: failed", preview)
            await self.act(pilot, "enter")
            self.assertIn("chore(openspec): broken — в работу", status_line(pilot.app))
        self.assertEqual(git_out("status", "--porcelain"), "")
        self.assertIn("status: ready", (state.CHANGES / "broken/meta.yaml").read_text(encoding="utf-8"))

    async def test_priority_window_sets_number_in_one_commit(self):
        self.change("first", priority=90)
        self.change("second", priority=100)
        self.change("third", priority=120)
        commits = int(git_out("rev-list", "--count", "HEAD"))
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            await self.act(pilot, "down", "p")
            self.assertEqual(pilot.app.selected, "second")
            window = pilot.app.screen
            self.assertIsInstance(window, tui.PriorityScreen)
            self.assertIn("приоритет уже 100", str(window.query_one("#priority-preview").content).lower())
            self.assertTrue(window.query_one("#apply").disabled)
            await self.act(pilot, "5", "enter")
            self.assertNotIsInstance(pilot.app.screen, tui.PriorityScreen)
            self.assertIn("priority: 5\n", (state.CHANGES / "second/meta.yaml").read_text(encoding="utf-8"))
            self.assertEqual(int(git_out("rev-list", "--count", "HEAD")), commits + 1)
            self.assertIn("chore(openspec): second — приоритет 5", status_line(pilot.app))
            self.assertEqual([r.split("\n")[0] for r in rows(pilot.app, "changes")], ["second", "first", "third"])

    async def test_priority_window_slider_and_invalid_value(self):
        self.change("first", priority=90)
        self.change("second", priority=100)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            await self.act(pilot, "down", "p")
            window = pilot.app.screen
            await self.act(pilot, "plus", "plus")
            self.assertEqual(window.query_one("#priority-input").value, "80")
            preview = str(window.query_one("#priority-preview").content)
            self.assertIn("встанет первым, перед first (90)", preview)
            self.assertIn("chore(openspec): second — приоритет 80", preview)
            await self.act(pilot, "right")
            self.assertEqual(window.query_one("#priority-input").value, "81")
            slider = window.query_one("#priority-slider")
            await pilot.click("#priority-slider", offset=(slider.content_region.width - 6, 0))
            await pilot.pause()
            self.assertEqual(window.query_one("#priority-input").value, "200")   # щелчок у правого края шкалы
            for wrong in ("", "-3"):
                window.query_one("#priority-input").value = wrong
                await pilot.pause()
                self.assertTrue(window.query_one("#apply").disabled)
                self.assertIn("целое число от 0", str(window.query_one("#priority-preview").content))
            await self.act(pilot, "escape")
            self.assertIn("priority: 100", (state.CHANGES / "second/meta.yaml").read_text(encoding="utf-8"))
            await self.act(pilot, "p", "plus", "plus")
            await pilot.click("#apply")
            await settle(pilot)
            await settle(pilot)
            self.assertIn("priority: 80", (state.CHANGES / "second/meta.yaml").read_text(encoding="utf-8"))

    async def test_queue_start_and_stop_keys(self):
        make = fake_command(self.bin, "make", "Очередь запущена в фоне")
        self.change("work")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            await self.act(pilot, "S")
            self.assertEqual(status_line(pilot.app), "Очередь не запущена")
            await self.act(pilot, "s")
            self.assertIsInstance(pilot.app.screen, tui.StartQueueScreen)
            await self.act(pilot, "escape")   # передумал: ни запуска, ни смены режима
            self.assertEqual(calls_of(make), [])
            self.assertFalse((state.LOGS / "approvals/AUTO").exists())
            await self.act(pilot, "s", "a")
            self.assertTrue((state.LOGS / "approvals/AUTO").exists())
            self.assertEqual(calls_of(make), ["--no-print-directory openspec_apply_background"])
            self.assertEqual(status_line(pilot.app), "Очередь запущена в фоне")
            (state.LOGS / ".queue.lock").mkdir()
            (state.LOGS / ".queue.lock/pid").write_text(str(os.getpid()), encoding="utf-8")
            await self.act(pilot, "s")
            self.assertIn(f"уже работает, PID {os.getpid()}", status_line(pilot.app))
            self.assertIn(f"работает, PID {os.getpid()}", str(pilot.app.query_one("#queue").content))
            await self.act(pilot, "S")
            self.assertEqual(calls_of(make)[1:], ["--no-print-directory openspec_apply_stop"])

    async def test_open_log_in_editor(self):
        editor = fake_command(self.bin, "editor")
        os.environ["EDITOR"] = f"{self.bin / 'editor'} --wait"
        self.change("work")
        (state.LOGS / "work.log").write_text("сессия исполнителя\n", encoding="utf-8")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            await self.act(pilot, "l")
            self.assertEqual(calls_of(editor), ["--wait logs/work.log"])
            await self.act(pilot, "e")
            self.assertEqual(status_line(pilot.app), "У work нет отчётов об ошибках")
            await self.act(pilot, "2")
            self.assertTrue(pilot.app.is_running)
            self.assertEqual(pilot.app.query_one("#docs", TabbedContent).active, "design")

    async def test_open_newest_report_without_editor(self):
        opened = fake_command(self.bin, "open")
        folder = self.change("broken", status="failed")
        error_report(folder, "2026-10-24_10-00-00", "сессия оборвалась")
        newest = error_report(folder, "2026-10-25_09-30-00", "не прошли проверки проекта")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            await self.act(pilot, "e")
            self.assertEqual(calls_of(opened), [str(newest)])
            self.assertTrue(pilot.app.is_running)

    async def test_action_errors_go_to_status_line(self):
        os.environ["EDITOR"] = str(self.bin / "нет-такого-редактора")
        folder = self.change("work")
        (state.LOGS / "work.log").write_text("сессия исполнителя\n", encoding="utf-8")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            await self.act(pilot, "l")
            self.assertIn("⚠ не открыл logs/work.log", status_line(pilot.app))
            (folder / "meta.yaml").write_text("status: [draft\n", encoding="utf-8")
            await self.act(pilot, "x")
            self.assertTrue(pilot.app.is_running)
            self.assertTrue(status_line(pilot.app).startswith("⚠ "))
            self.assertFalse(pilot.app.acting)

    async def test_allow_request_from_queue_panel(self):
        self.change("work")
        long_command = "./venv/bin/python manage.py check && " + " && ".join(f"echo шаг-{n}" for n in range(40))
        self.approval_request("100000-aaaa", "work", long_command, waited_s=120)
        self.approval_request("100100-bbbb", "work", "ls .claude", waited_s=60)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await self.act(pilot, "5")
            listing = pilot.app.query_one("#approvals")
            self.assertTrue(listing.display)
            first = rows(pilot.app, "approvals")[0]
            self.assertIn(f"Bash: {long_command}", first)
            # время округляется до секунды: на её границе возможен сдвиг на одну
            self.assertRegex(first, r"ждёт (2 мин 0\d|1 мин 59) с")
            self.assertRegex(first, r"до отказа (7 мин 0\d|6 мин 59) с")
            self.assertIn(f"Bash: {long_command}", state_text(pilot.app, "progress"))
            await self.act(pilot, "w", "down", "y")
            answers = state.LOGS / "approvals"
            self.assertEqual((answers / "100100-bbbb.answer").read_text(encoding="utf-8"), "allow")
            self.assertFalse((answers / "100000-aaaa.answer").exists())
            self.assertEqual(len(rows(pilot.app, "approvals")), 1)
            self.assertIn("Разрешено: work — Bash: ls .claude", status_line(pilot.app))
            await self.act(pilot, "n")
            self.assertEqual((answers / "100000-aaaa.answer").read_text(encoding="utf-8"), "deny")
            self.assertFalse(listing.display)
            self.assertEqual(pilot.app.focused.id, "changes")
            history = (state.CHANGES / "work/approvals.log").read_text(encoding="utf-8").splitlines()
            self.assertRegex(history[0], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d  разрешено  Bash: ls \.claude$")
            self.assertTrue(history[1].endswith(f"отказано  Bash: {long_command}"))
            await self.act(pilot, "y")
            self.assertEqual(status_line(pilot.app), "Запросов подтверждения нет")
        self.assertFalse(state.has_uncommitted("work"))   # история change — в .gitignore

    async def test_auto_approval_toggle_and_history(self):
        editor = fake_command(self.bin, "editor")
        os.environ["EDITOR"] = str(self.bin / "editor")
        self.change("work")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            self.assertIn("Подтверждения: вручную", str(pilot.app.query_one("#queue").content))
            await self.act(pilot, "h")
            self.assertEqual(status_line(pilot.app), "Решений по подтверждениям ещё не было")
            await self.act(pilot, "u")
            self.assertTrue((state.LOGS / "approvals/AUTO").exists())
            self.assertIn("подтверждения автоматически", str(pilot.app.query_one("#queue").content))
            (state.LOGS / "approvals/history.log").write_text("2026-10-25 10:00:00  work  авто  Bash: ls\n",
                                                               encoding="utf-8")
            await self.act(pilot, "h")
            self.assertEqual(calls_of(editor), ["logs/approvals/history.log"])
            await self.act(pilot, "u")
            self.assertFalse((state.LOGS / "approvals/AUTO").exists())
            self.assertIn("Подтверждения: вручную", str(pilot.app.query_one("#queue").content))


@unittest.skipUnless(HAS_TEXTUAL, "нет Textual: ./venv/bin/pip install -r openspec/queue_mode/requirements.txt")
class KeyHintsTest(ChangesRepo, unittest.IsolatedAsyncioTestCase):
    """Подсказка клавиш внизу, номера вкладок и окно помощи."""
    async def asyncSetUp(self):
        asyncio.get_running_loop().slow_callback_duration = 1
        state.LOGS.mkdir()

    approval_request = ActionsBase.approval_request

    async def test_hints_fit_80_columns_and_are_clickable(self):
        folder = self.change("broken", status="failed")   # больше всего подсказок: всё применимо сразу
        error_report(folder, "2026-10-25_09-30-00", "не прошли проверки проекта")
        (state.LOGS / "broken.log").write_text("сессия исполнителя\n", encoding="utf-8")
        self.approval_request("100000-aaaa", "broken", "ls .claude", waited_s=10)
        async with tui.QueueTui().run_test(size=(80, 40)) as pilot:
            await settle(pilot)
            await settle(pilot)
            labels = hint_labels(pilot.app)
            self.assertEqual(labels, ["статус", "приоритет", "лог", "отчёт", "запустить очередь", "запросы", "автоподтверждение",
                                      "помощь", "выход"])
            lines = hint_lines(pilot.app)
            self.assertLessEqual(len(lines), 2)
            self.assertTrue(lines[-1].endswith("q выход"))
            for key, label, _ in pilot.app.query_one("#keys").hints:
                self.assertTrue(any(f"{key} {label}" in line for line in lines), f"{key} {label} разорвана")
            row = next(y for y, line in enumerate(lines) if "? помощь" in line)
            await pilot.click("#keys", offset=(1 + lines[row].index("?"), row))
            await pilot.pause()
            self.assertIsInstance(pilot.app.screen, tui.HelpScreen)

    async def test_hints_follow_focus_selection_and_queue(self):
        self.change("shell", status="in_progress")
        self.change("done", archived=True)
        (state.LOGS / "done.log").write_text("сессия исполнителя\n", encoding="utf-8")
        (state.LOGS / ".queue.lock").mkdir()
        (state.LOGS / ".queue.lock/pid").write_text(str(os.getpid()), encoding="utf-8")
        self.approval_request("100000-aaaa", "shell", "ls .claude", waited_s=10)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            self.assertEqual(pilot.app.selected, "shell")
            labels = hint_labels(pilot.app)
            self.assertNotIn("статус", labels)
            self.assertNotIn("приоритет", labels)
            self.assertIn("остановить очередь", labels)
            self.assertNotIn("запустить очередь", labels)
            await pilot.press("w")
            await pilot.pause()
            self.assertEqual(hint_labels(pilot.app),
                             ["подробнее", "разрешить", "отклонить", "автоподтверждение", "история решений", "помощь", "выход"])
            await pilot.press("a")
            await settle(pilot)
            self.assertEqual(pilot.app.selected, "done")
            labels = hint_labels(pilot.app)
            self.assertIn("лог", labels)
            self.assertNotIn("статус", labels)
            self.assertNotIn("отчёт", labels)

    async def test_hints_hide_what_would_be_refused(self):
        self.change("top", priority=0)               # status: ready
        self.change("writing", status="draft", committed=False)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            self.assertEqual(pilot.app.selected, "top")
            labels = hint_labels(pilot.app)
            self.assertIn("статус", labels)
            self.assertIn("приоритет", labels)
            await pilot.press("down")
            await settle(pilot)
            self.assertEqual(pilot.app.selected, "writing")
            labels = hint_labels(pilot.app)
            for label in ("статус", "приоритет"):
                self.assertNotIn(label, labels)      # дописывается: папка не закоммичена

    async def test_hints_follow_focus_after_help_closes(self):
        self.change("work")
        self.approval_request("100000-aaaa", "work", "ls .claude", waited_s=10)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            await pilot.press("w", "question_mark")
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            self.assertIsInstance(pilot.app.focused, tui.ApprovalList)
            self.assertEqual(hint_labels(pilot.app),
                             ["подробнее", "разрешить", "отклонить", "автоподтверждение", "история решений", "помощь", "выход"])

    async def test_tab_number_opens_tab(self):
        self.change("work")
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            tabs = pilot.app.query_one("#docs", TabbedContent)
            self.assertEqual(str(tabs.get_tab("progress").label), "5 Прогресс")
            self.assertEqual(str(tabs.get_tab("log").label), "9 Лог очереди")
            await pilot.press("5")
            await pilot.pause()
            self.assertEqual(tabs.active, "progress")

    async def test_help_lists_every_key_and_returns_focus(self):
        self.change("work")
        self.change("done", archived=True)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            await pilot.press("a")
            await settle(pilot)
            await pilot.press("question_mark")
            await pilot.pause()
            help_keys = {key for rows in tui.HELP.values() for keys, _ in rows for key in keys.split()}
            widgets = [tui.QueueTui, tui.Panel, tui.DocView, tui.ReportList, tui.ApprovalList, tui.QueueLog, tui.HelpScreen,
                       tui.StatusScreen, tui.StartQueueScreen, tui.ApprovalScreen, tui.PriorityScreen, tui.PrioritySlider]
            for widget in widgets:
                for binding in widget.BINDINGS:
                    for key in binding.key.split(","):
                        shown = pilot.app.get_key_display(tui.Binding(key, binding.action))
                        self.assertIn(shown, help_keys, f"{widget.__name__}: {key} нет в помощи")
            text = str(pilot.app.screen.query_one("#help-text").content)
            self.assertIn("палитра команд", text)
            self.assertIn("щелчок выбирает", text)
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(pilot.app.focused.id, "archive")
            self.assertEqual(pilot.app.selected, "done")
            await pilot.press("question_mark")
            await pilot.pause()
            await pilot.press("question_mark")
            await pilot.pause()
            self.assertNotIsInstance(pilot.app.screen, tui.HelpScreen)


@unittest.skipUnless(HAS_TEXTUAL, "нет Textual: ./venv/bin/pip install -r openspec/queue_mode/requirements.txt")
class DialogsTest(ActionsBase):
    """Окно запроса подтверждения и индикатор фоновой очереди."""
    EDIT = {"file_path": ".claude/skills/ui-designer/SKILL.md", "old_string": "старый абзац", "new_string": "новый абзац"}

    async def test_banner_shows_queue_at_work(self):
        self.change("work", status="in_progress")
        (state.LOGS / ".queue.lock").mkdir()
        (state.LOGS / ".queue.lock/pid").write_text(str(os.getpid()), encoding="utf-8")
        self.approval_request("100000-aaaa", "work", "ls .claude", waited_s=10)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await self.act(pilot, "8")
            banner = banner_line(pilot.app)
            self.assertIn(f"работает · PID {os.getpid()}", banner)
            self.assertRegex(banner, r"work: [^·]+ · ")
            self.assertNotIn("work: …", banner)
            self.assertIn("подтверждения: вручную", banner)
            self.assertIn("ждут: 1", banner)
            self.assertEqual(banner_colors(pilot.app), {"● Очередь работает": "success", "вручную": "success"})
            (state.LOGS / ".queue.lock/pid").unlink()
            (state.LOGS / "approvals").mkdir(exist_ok=True)
            (state.LOGS / "approvals/AUTO").touch()
            await pilot.pause(tui.REFRESH_S + 0.5)
            self.assertIn("не запущена · s — запустить", banner_line(pilot.app))
            self.assertEqual(banner_colors(pilot.app), {"○ Очередь не запущена": "error", "⚡ авто": "error"})

    async def test_request_window_shows_edit_and_allows(self):
        self.change("work")
        self.approval_request("100000-aaaa", "work", "", waited_s=30, tool="Edit", tool_input=self.EDIT)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await self.act(pilot, "3", "d", "enter")   # Enter в документе запрос не открывает
            self.assertNotIsInstance(pilot.app.screen, tui.ApprovalScreen)
            await self.act(pilot, "w")
            self.assertIn("⏎", [key for key, _, _ in pilot.app.query_one("#keys").hints])
            await self.act(pilot, "enter")
            window = pilot.app.screen
            self.assertIsInstance(window, tui.ApprovalScreen)
            text = str(window.query_one("#request-text").content)
            self.assertIn("файл: .claude/skills/ui-designer/SKILL.md", text)
            self.assertIn("- старый абзац\n+ новый абзац", text)
            self.assertIn("work · Edit", str(window.query_one("#request-header").content))
            self.assertEqual(hint_labels(pilot.app), ["разрешить", "отклонить", "разрешать всё автоматически", "закрыть"])
            await self.act(pilot, "y")
            self.assertNotIsInstance(pilot.app.screen, tui.ApprovalScreen)
            self.assertEqual((state.LOGS / "approvals/100000-aaaa.answer").read_text(encoding="utf-8"), "allow")
            self.assertFalse(pilot.app.query_one("#approvals").display)
            self.assertIn("разрешено", (state.CHANGES / "work/approvals.log").read_text(encoding="utf-8"))

    async def test_double_click_opens_single_click_selects(self):
        self.change("work")
        self.approval_request("100000-aaaa", "work", "ls .claude", waited_s=30)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await settle(pilot)
            await pilot.click(tui.Approval)
            await pilot.pause()
            self.assertNotIsInstance(pilot.app.screen, tui.ApprovalScreen)
            await pilot.click(tui.Approval, times=2)
            await pilot.pause()
            self.assertIsInstance(pilot.app.screen, tui.ApprovalScreen)
            self.assertIn("команда:\nls .claude", str(pilot.app.screen.query_one("#request-text").content))

    async def test_request_gone_while_window_open(self):
        self.change("work")
        self.approval_request("100000-aaaa", "work", "ls .claude", waited_s=30)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await self.act(pilot, "w", "enter")
            window = pilot.app.screen
            (state.LOGS / "approvals/100000-aaaa.json").unlink()
            await pilot.pause(tui.REFRESH_S + 0.5)
            self.assertIn("больше не ждёт", str(window.query_one("#request-header").content))
            self.assertTrue(window.query_one("#allow").disabled)
            self.assertFalse(window.query_one("#close").disabled)
            await self.act(pilot, "y")
            self.assertIs(pilot.app.screen, window)
            self.assertFalse((state.LOGS / "approvals/100000-aaaa.answer").exists())

    async def test_auto_from_window_and_dangerous_request(self):
        self.change("work")
        self.approval_request("100000-aaaa", "work", "ls .claude", waited_s=30)
        self.approval_request("100100-bbbb", "work", "git push origin master", waited_s=20)
        async with tui.QueueTui().run_test(size=SIZE) as pilot:
            await self.act(pilot, "w", "enter", "a")
            self.assertTrue((state.LOGS / "approvals/AUTO").exists())
            self.assertEqual((state.LOGS / "approvals/100000-aaaa.answer").read_text(encoding="utf-8"), "allow")
            self.assertIn("⚡ авто", banner_line(pilot.app))
            await self.act(pilot, "w", "enter")
            window = pilot.app.screen
            self.assertFalse(window.query("#auto"))
            self.assertEqual(hint_labels(pilot.app), ["разрешить", "отклонить", "закрыть"])
            self.assertIn("всегда подтверждается вручную", str(window.query_one("#request-danger").content))
            await self.act(pilot, "a")
            self.assertIs(pilot.app.screen, window)
            self.assertFalse((state.LOGS / "approvals/100100-bbbb.answer").exists())

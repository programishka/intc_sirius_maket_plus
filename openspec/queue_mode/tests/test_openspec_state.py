"""Тесты чтения состояния changes (openspec_state) и выбора следующего change (queue_cli.py next).

Запуск из корня репозитория:
  ./venv/bin/python -m unittest discover openspec/queue_mode/tests

Каждый тест работает во временном git-репозитории со своими openspec/changes/,
без настоящего claude и без сети.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

QUEUE_DIR = Path(__file__).resolve().parent.parent
FIXTURE = Path(__file__).resolve().parent / "session_with_subagent.jsonl"
# Модули очереди лежат на папку выше тестов
sys.path.append(str(QUEUE_DIR))
# Без __pycache__ рядом с модулем: там, где его нет в .gitignore, он остановил бы разовый запуск очереди
sys.dont_write_bytecode = True

import openspec_state as state  # noqa: E402

TASKS = """# Tasks

## 1. Реализация

- [x] 1.1 сделать модель
- [ ] 1.2 сделать экран

## 2. Независимое ревью

- [ ] 2.1 ревью пройдено
- [ ] 2.2 Delta specs синхронизированы (sync)
"""


class ChangesRepo(unittest.TestCase):
    """Временный git-репозиторий с openspec/changes/; тест работает из его корня."""

    def setUp(self):
        self.old_cwd = Path.cwd()
        self.root = Path(tempfile.mkdtemp(prefix="openspec_state_"))
        os.chdir(self.root)
        self.addCleanup(self.restore)
        (self.root / "openspec/changes/archive").mkdir(parents=True)
        (self.root / ".gitignore").write_text(
            "openspec/changes/*/errors/\nopenspec/changes/**/stats.json\nopenspec/changes/**/approvals.log\n",
            encoding="utf-8")
        self.git("init", "-q")
        self.commit()

    def restore(self):
        os.chdir(self.old_cwd)
        shutil.rmtree(self.root, ignore_errors=True)

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       check=True, capture_output=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "test")

    def change(self, cid, status="ready", priority=100, depends_on=(), group=None,
               tasks=TASKS, archived=False, committed=True):
        folder = state.ARCHIVE / f"2026-10-01-{cid}" if archived else state.CHANGES / cid
        folder.mkdir(parents=True)
        meta = f"status: {status}  # комментарий\npriority: {priority}\ndepends_on: [{', '.join(depends_on)}]\n"
        if group:
            meta += f"group: {group}\n"
        (folder / "meta.yaml").write_text(meta, encoding="utf-8")
        (folder / "tasks.md").write_text(tasks, encoding="utf-8")
        if committed:
            self.commit()
        return folder

    def queue(self, *args) -> str:
        return subprocess.run([sys.executable, str(QUEUE_DIR / "queue_cli.py"), *args],
                              capture_output=True, text=True, check=True).stdout

    def next_change(self) -> str:
        return self.queue("next").strip()


class NextChangeTest(ChangesRepo):
    def test_only_ready_is_taken(self):
        for status in ("draft", "in_progress", "failed", "postponed", "cancelled"):
            self.change(f"a-{status}", status=status, priority=1)
        self.assertEqual(self.next_change(), "")
        self.change("z-ready")
        self.assertEqual(self.next_change(), "z-ready")

    def test_change_without_meta_is_draft(self):
        (state.CHANGES / "bare").mkdir()
        self.assertEqual(state.read_meta("bare"),
                         {"status": "draft", "priority": 100, "depends_on": [], "group": None})

    def test_uncommitted_ready_is_not_taken(self):
        self.change("fresh", committed=False)
        self.assertTrue(state.has_uncommitted("fresh"))
        self.assertEqual(self.next_change(), "")
        self.commit()
        self.assertEqual(self.next_change(), "fresh")

    def test_errors_and_stats_do_not_block(self):
        folder = self.change("work")
        (folder / "errors").mkdir()
        (folder / "errors/2026-10-25_01-00-00.log").write_text("Причина: …\n", encoding="utf-8")
        (folder / "stats.json").write_text("{}\n", encoding="utf-8")
        self.assertFalse(state.has_uncommitted("work"))
        self.assertEqual(self.next_change(), "work")

    def test_dependency_must_be_archived(self):
        self.change("part-2", depends_on=["part-1"])
        self.change("part-1", status="draft")
        self.assertEqual(state.blockers(state.read_meta("part-2"), state.archived_ids()), ["part-1"])
        self.assertEqual(self.next_change(), "")
        shutil.rmtree(state.CHANGES / "part-1")
        self.change("part-1", archived=True)
        self.assertEqual(state.archived_ids(), {"part-1"})
        self.assertEqual(self.next_change(), "part-2")

    def test_priority_then_name(self):
        self.change("bbb")
        self.change("aaa")
        self.assertEqual(self.next_change(), "aaa")
        self.change("zzz", priority=5)
        self.assertEqual(self.next_change(), "zzz")


class GroupsAndTasksTest(ChangesRepo):
    def test_group_position_counts_archived_part(self):
        self.change("dates-model", group="dates", archived=True)
        self.change("dates-api", group="dates", depends_on=["dates-model"])
        self.change("dates-ui", group="dates", depends_on=["dates-api"])
        metas = {**state.archived_metas(), **dict(state.active())}
        positions = state.group_positions(metas)
        self.assertEqual(positions["dates-api"], "dates 2/3")
        self.assertEqual(positions["dates-ui"], "dates 3/3")
        listing = self.queue("list")
        self.assertIn("dates 3/3", listing)
        self.assertIn("(ждёт: dates-api)", listing)

    def test_warning_for_cancelled_dependency(self):
        self.change("gone", status="cancelled")
        self.change("after", depends_on=["gone"])
        self.assertIn("⚠ зависит от отменённого: gone", self.queue("list"))

    def test_warning_for_part_without_group_prefix(self):
        self.change("fix-dates", group="lesson-dates")
        self.assertIn("⚠ имя не начинается с группы lesson-dates-", self.queue("list"))
        self.assertEqual(self.next_change(), "fix-dates")

    def test_unknown_status_is_rejected(self):
        folder = self.change("work", status="draft")
        before = (folder / "meta.yaml").read_text(encoding="utf-8")
        r = subprocess.run([sys.executable, str(QUEUE_DIR / "queue_cli.py"), "set", "work", "done"],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Допустимые: cancelled, draft, failed, in_progress, postponed, ready", r.stderr)
        self.assertEqual((folder / "meta.yaml").read_text(encoding="utf-8"), before)

    def test_status_change_keeps_comments(self):
        folder = self.change("work", status="draft")
        self.queue("set", "work", "ready")
        self.assertTrue((folder / "meta.yaml").read_text(encoding="utf-8").startswith("status: ready # комментарий\n"))

    def test_task_counts(self):
        folder = self.change("work")
        self.assertEqual(state.task_counts(folder), (1, 4))
        self.assertEqual(state.task_counts(state.CHANGES / "missing"), (0, 0))

    def test_review_rounds(self):
        folder = self.change("work")
        self.assertEqual(state.review_rounds(folder), 0)
        (folder / "review.md").write_text(
            "# Ревью\n\n## Круг 1 — есть критичные\n\n- …\n\n## Круг 2 — принято\n", encoding="utf-8")
        self.assertEqual(state.review_rounds(folder), 2)

    def test_stage_by_tasks_and_review(self):
        folder = self.change("work")
        idle = {"session_running": False, "acted": False, "pending": []}
        self.assertEqual(state.stage_now("work", folder, idle), ("1. Реализация", "Ревью: круг 1"))
        (folder / "tasks.md").write_text(TASKS.replace("- [ ] 1.2", "- [x] 1.2"), encoding="utf-8")
        (folder / "review.md").write_text("## Круг 1 — есть критичные\n", encoding="utf-8")
        self.assertEqual(state.stage_now("work", folder, idle), ("Ревью: круг 2", "Синхронизация specs"))

    def test_stage_of_queue_and_reading_context(self):
        folder = self.change("work")
        state.LOGS.mkdir()
        (state.LOGS / "work.stage").write_text("Проверки проекта\n", encoding="utf-8")
        self.assertEqual(state.stage_now("work", folder, {}), ("Проверки проекта", "Архивация"))
        (state.LOGS / "work.stage").write_text("Исполнитель\n", encoding="utf-8")
        reading = {"session_running": True, "acted": False, "pending": []}
        self.assertEqual(state.stage_now("work", folder, reading), ("Чтение контекста", "1. Реализация"))


class SessionStreamTest(ChangesRepo):
    """Урезанный настоящий stream-json (logs/<change>.<N>-<effort>.jsonl) с исполнителем, фоновой командой
    и субагентом openspec-reviewer; в событиях оставлены только поля, которые читает summarize_session."""

    def setUp(self):
        super().setUp()
        state.AGENTS.mkdir(parents=True)
        (state.AGENTS / "openspec-reviewer.md").write_text(
            "---\nname: openspec-reviewer\nmodel: opus\neffort: high\n---\n", encoding="utf-8")
        self.session = state.summarize_session(FIXTURE)

    def test_executor_tokens_without_double_count(self):
        # Сообщение исполнителя приходит несколькими событиями с одним message.id — считается один раз;
        # сообщения самого субагента (parent_tool_use_id) в токены исполнителя не входят.
        self.assertEqual(self.session["executor_tokens"], 301533)
        self.assertEqual(self.session["executor_cache_read"], 280125)
        self.assertEqual(self.session["model"], "claude-opus-5-5")

    def test_subagent_type_model_tokens(self):
        self.assertEqual(self.session["subagents"], [{
            "type": "openspec-reviewer", "running": False, "tokens": 65607, "tool_uses": 22,
            "duration_s": 364, "status": "completed", "model": "claude-opus-5-5", "effort": "high"}])

    def test_background_and_last_action(self):
        self.assertEqual(self.session["background"], 1)
        self.assertEqual(self.session["background_running"], [])
        self.assertTrue(self.session["acted"])
        self.assertEqual(self.session["last_action"], "запускает субагента openspec-reviewer")

    def test_spending_cost_and_cache_share(self):
        state.LOGS.mkdir()
        shutil.copy(FIXTURE, state.LOGS / "work.1-medium.jsonl")
        sp = state.spending("work")
        self.assertAlmostEqual(sp["cost"], 0.8897407)
        self.assertEqual((sp["sessions"], sp["effort"], sp["subagents"], sp["finished"]), (1, "medium", 65607, 1))
        self.assertFalse(sp["session_running"])
        self.assertEqual(100 * sp["cache_read"] // sp["executor"], 92)

    def test_unfinished_last_line_is_skipped(self):
        stream = self.root / "running.jsonl"
        stream.write_text(FIXTURE.read_text(encoding="utf-8").rsplit("\n", 2)[0] + '\n{"type": "res',
                          encoding="utf-8")
        session = state.summarize_session(stream)
        self.assertIsNone(session["result"])
        self.assertEqual(session["executor_tokens"], 301533)

    def test_catching_up_in_portions_equals_whole(self):
        # Поток пишется кусками, разрезанными посреди строки и посреди многобайтовой буквы
        data = FIXTURE.read_bytes()
        stream = self.root / "growing.jsonl"
        stream.write_bytes(b"")
        tally = state.SessionTally(stream)
        cut_in_letter = data.index("Прогон".encode()) + 1
        for start, end in ((0, 700), (700, cut_in_letter), (cut_in_letter, 5000), (5000, len(data))):
            with open(stream, "ab") as f:
                f.write(data[start:end])
            tally.catch_up()
        self.assertEqual(tally.summary(), self.session)

    def test_rewritten_stream_is_read_from_start(self):
        stream = self.root / "again.jsonl"
        shutil.copy(FIXTURE, stream)
        tally = state.SessionTally(stream).catch_up()
        stream.unlink()
        shutil.copy(FIXTURE, stream)
        self.assertEqual(tally.catch_up().summary(), self.session)

    def test_spending_reads_only_new_lines(self):
        state.LOGS.mkdir()
        stream = state.LOGS / "work.1-medium.jsonl"
        lines = FIXTURE.read_text(encoding="utf-8").splitlines(keepends=True)
        stream.write_text("".join(lines[:-1]), encoding="utf-8")
        first = state.spending("work")
        self.assertTrue(first["session_running"])
        with open(stream, "a", encoding="utf-8") as f:
            f.write(lines[-1])
        with mock.patch.object(state.SessionTally, "add", wraps=state.SessionTally.add, autospec=True) as add:
            sp = state.spending("work")
        self.assertEqual(add.call_count, 1)
        self.assertFalse(sp["session_running"])
        self.assertEqual(sp["streams"], [{"model": "claude-opus-5-5", "effort": "medium", "running": False}])
        self.assertAlmostEqual(sp["cost"], 0.8897407)

    def test_tallies_of_removed_streams_are_dropped(self):
        state.LOGS.mkdir()
        gone, kept = state.LOGS / "old.1-medium.jsonl", state.LOGS / "work.1-medium.jsonl"
        shutil.copy(FIXTURE, gone)
        shutil.copy(FIXTURE, kept)
        state.tally_of(gone)
        gone.unlink()
        state.tally_of(kept)
        self.assertNotIn(gone.resolve(), state._tallies)
        self.assertIn(kept.resolve(), state._tallies)

    def test_progress_output_uses_spending(self):
        state.LOGS.mkdir()
        self.change("work", status="in_progress")
        shutil.copy(FIXTURE, state.LOGS / "work.1-medium.jsonl")
        out = subprocess.run([sys.executable, str(QUEUE_DIR / "stats.py"), "progress"],
                             capture_output=True, text=True, check=True).stdout
        self.assertIn("исполнитель 301.5k (из них чтение кэша 92%) · субагенты 65.6k", out)
        self.assertIn("Стоимость: $0.89", out)


def error_report(folder: Path, stamp: str, reason: str) -> Path:
    """Отчёт о неудаче в формате run-queue.sh (write_error_report)."""
    (folder / "errors").mkdir(exist_ok=True)
    f = folder / "errors" / f"{stamp}.log"
    f.write_text(f"Change:  {folder.name}\nВремя:   {stamp}\nПричина: {reason}\n\nНеотмеченные задачи:\n"
                 "- [ ] 1.2 сделать экран\n\nСессии исполнителя — последний ответ каждой:\n"
                 "=== model=opus effort=medium ===\nНе успел.\nПовторить с high.\n", encoding="utf-8")
    return f


def git_out(*args) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


class MetaCommitTest(ChangesRepo):
    """Смена статуса и приоритета клавишей: правка meta.yaml и узкий коммит только этого файла."""

    def setUp(self):
        super().setUp()
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@t")

    def test_ready_commits_only_meta(self):
        folder = self.change("work", status="draft", group="lesson-dates")
        commits = git_out("rev-list", "--count", "HEAD")
        message = state.commit_status("work", "ready")
        self.assertEqual(message, f"{git_out('rev-parse', '--short', 'HEAD').strip()} chore(lesson-dates): work — в работу")
        self.assertTrue((folder / "meta.yaml").read_text(encoding="utf-8").startswith("status: ready # комментарий\n"))
        self.assertEqual(int(git_out("rev-list", "--count", "HEAD")), int(commits) + 1)
        self.assertEqual(git_out("show", "--name-only", "--format=%s", "HEAD").split(),
                         ["chore(lesson-dates):", "work", "—", "в", "работу", "openspec/changes/work/meta.yaml"])
        self.assertEqual(git_out("status", "--porcelain"), "")
        self.assertEqual(self.next_change(), "work")

    def test_staged_foreign_file_stays_in_index(self):
        self.change("work")
        Path("code.py").write_text("print('правка автора')\n", encoding="utf-8")
        self.git("add", "code.py")
        self.assertTrue(state.commit_status("work", "postponed").endswith(" chore(openspec): work — отложен"))
        self.assertEqual(git_out("show", "--name-only", "--format=", "HEAD").split(), ["openspec/changes/work/meta.yaml"])
        self.assertEqual(git_out("status", "--porcelain"), "A  code.py\n")

    def test_rejected_commit_restores_meta(self):
        folder = self.change("work", status="draft")
        before = (folder / "meta.yaml").read_text(encoding="utf-8")
        hook = Path(".git/hooks/pre-commit")
        hook.write_text("#!/bin/sh\necho 'хук против' >&2\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        with self.assertRaises(state.ChangeRefused) as refused:
            state.commit_status("work", "ready")
        self.assertIn("хук против", str(refused.exception))
        self.assertEqual((folder / "meta.yaml").read_text(encoding="utf-8"), before)
        self.assertEqual(git_out("status", "--porcelain"), "")

    def test_refused_while_writing_or_in_work(self):
        folder = self.change("writing", status="draft")
        self.change("busy", status="in_progress")
        (folder / "proposal.md").write_text("# Proposal\n", encoding="utf-8")
        for cid, reason in (("writing", "незакоммичены proposal.md — сначала закоммитьте их"), ("busy", "в работе у очереди")):
            before = (state.CHANGES / cid / "meta.yaml").read_text(encoding="utf-8")
            for action in (lambda: state.commit_status(cid, "cancelled"), lambda: state.commit_priority(cid, 5)):
                with self.assertRaises(state.ChangeRefused) as refused:
                    action()
                self.assertIn(reason, str(refused.exception))
                self.assertEqual((state.CHANGES / cid / "meta.yaml").read_text(encoding="utf-8"), before)
        self.assertEqual(git_out("status", "--porcelain"), "?? openspec/changes/writing/proposal.md\n")

    def test_elapsed_survives_mark_being_rewritten(self):
        state.LOGS.mkdir(exist_ok=True)
        (state.LOGS / "work.started").write_text("", encoding="utf-8")   # очередь как раз переписывает отметку
        self.assertEqual(state.elapsed("work"), "")

    def test_failed_returns_to_work_with_queue_edit(self):
        folder = self.change("broken", status="ready")
        state.write_meta_field("broken", "status", "failed")   # так пишет очередь: без коммита
        self.assertEqual(state.files_blocking_commit("broken"), [])
        preview = state.status_preview("broken")
        self.assertEqual(preview["status"], "failed")
        self.assertEqual([s for s, _ in preview["choices"]], ["ready", "draft", "postponed", "cancelled"])
        self.assertEqual(preview["meta_diff"], ["-status: ready  # комментарий", "+status: failed # комментарий"])
        self.assertTrue(state.commit_status("broken", "ready").endswith(" chore(openspec): broken — в работу"))
        self.assertEqual(git_out("show", "--name-only", "--format=", "HEAD").split(), ["openspec/changes/broken/meta.yaml"])
        self.assertEqual(git_out("status", "--porcelain"), "")
        self.assertIn("status: ready", (folder / "meta.yaml").read_text(encoding="utf-8"))

    def test_other_uncommitted_files_block_and_queue_skips(self):
        folder = self.change("work")
        (folder / "proposal.md").write_text("# Proposal\n", encoding="utf-8")
        (folder / "заметки автора.md").write_text("черновик\n", encoding="utf-8")
        self.assertEqual(sorted(state.uncommitted_files("work")), ["proposal.md", "заметки автора.md"])
        (folder / "заметки автора.md").unlink()
        (folder / "tasks.md").rename(folder / "задачи.md")   # переименование в рабочей копии: git add -N
        self.git("add", "-N", str(folder / "задачи.md"))
        self.assertEqual(sorted(state.uncommitted_files("work")), ["proposal.md", "задачи.md"])
        (folder / "задачи.md").rename(folder / "tasks.md")
        self.git("reset", "-q", "--", str(folder / "задачи.md"))
        state.write_meta_field("work", "status", "draft")
        preview = state.status_preview("work")
        self.assertEqual(preview["blocking"], ["proposal.md"])
        self.assertEqual([s for s, _ in preview["choices"]], ["ready", "postponed", "cancelled"])
        self.assertEqual(dict(preview["choices"])["postponed"], "chore(openspec): work — отложен")
        with self.assertRaises(state.ChangeRefused) as refused:
            state.commit_status("work", "ready")
        self.assertIn("незакоммичены proposal.md", str(refused.exception))
        state.write_meta_field("work", "status", "ready")
        self.assertEqual(self.next_change(), "")   # очередь по-прежнему не берёт change с правками

    def test_priority_set_in_one_commit(self):
        folder = self.change("work", priority=100)
        commits = int(git_out("rev-list", "--count", "HEAD"))
        self.assertTrue(state.commit_priority("work", 5).endswith(" chore(openspec): work — приоритет 5"))
        self.assertEqual(int(git_out("rev-list", "--count", "HEAD")), commits + 1)
        self.assertEqual(git_out("show", "--name-only", "--format=", "HEAD").split(), ["openspec/changes/work/meta.yaml"])
        self.assertIn("priority: 5\n", (folder / "meta.yaml").read_text(encoding="utf-8"))
        for wrong, reason in ((-3, "целое число от 0"), (5, "уже 5 — менять нечего")):
            with self.assertRaises(state.ChangeRefused) as refused:
                state.commit_priority("work", wrong)
            self.assertIn(reason, str(refused.exception))
        self.assertEqual(int(git_out("rev-list", "--count", "HEAD")), commits + 1)

    def test_queue_set_only_writes_file(self):
        folder = self.change("work", status="draft")
        commits = git_out("rev-list", "--count", "HEAD")
        self.queue("set", "work", "ready")
        self.assertEqual(git_out("rev-list", "--count", "HEAD"), commits)
        self.assertEqual(git_out("status", "--porcelain"), " M openspec/changes/work/meta.yaml\n")
        self.assertIn("status: ready", (folder / "meta.yaml").read_text(encoding="utf-8"))


class ErrorsAndRelationsTest(ChangesRepo):
    def test_error_reports_newest_first(self):
        folder = self.change("work", status="failed")
        self.assertEqual(state.error_reports("work"), [])
        error_report(folder, "2026-10-24_10-00-00", "сессия оборвалась")
        error_report(folder, "2026-10-25_09-30-00", "не прошли проверки проекта")
        reports = state.error_reports("work")
        self.assertEqual([r["reason"] for r in reports], ["не прошли проверки проекта", "сессия оборвалась"])
        self.assertEqual(reports[0]["time"], "2026-10-25_09-30-00")
        self.assertEqual(reports[0]["tasks"], ["1.2 сделать экран"])
        self.assertEqual((reports[0]["summary"], reports[0]["next_step"]), ("Не успел.", "Повторить с high."))
        self.assertIn("Неотмеченные задачи:", reports[1]["text"])

    def test_relations_of_group_part(self):
        self.change("openspec-tui-queue-spec", group="openspec-tui", archived=True)
        self.change("openspec-tui-shell", status="in_progress", group="openspec-tui",
                    depends_on=["openspec-tui-queue-spec"])
        self.change("openspec-tui-state", group="openspec-tui", depends_on=["openspec-tui-shell"])
        self.change("openspec-tui-actions", group="openspec-tui", depends_on=["openspec-tui-state"])
        self.change("other")
        r = state.relations("openspec-tui-state")
        self.assertEqual(r["depends"], [("openspec-tui-shell", "in_progress")])
        self.assertEqual(r["dependents"], [("openspec-tui-actions", "ready")])
        self.assertEqual(r["group"], "openspec-tui")
        self.assertEqual([cid for cid, _ in r["parts"]], ["openspec-tui-queue-spec", "openspec-tui-shell",
                                                          "openspec-tui-state", "openspec-tui-actions"])
        self.assertEqual(r["parts"][0], ("openspec-tui-queue-spec", "archived"))
        self.assertEqual(r["cancelled"], [])

    def test_relations_warn_about_cancelled_and_missing(self):
        self.change("gone", status="cancelled")
        self.change("after", depends_on=["gone", "nowhere"])
        r = state.relations("after")
        self.assertEqual(r["depends"], [("gone", "cancelled"), ("nowhere", "missing")])
        self.assertEqual(r["cancelled"], ["gone"])
        self.assertEqual(state.relations("gone")["dependents"], [("after", "ready")])
        self.assertEqual((r["group"], r["parts"]), (None, []))


class LogTailTest(ChangesRepo):
    def test_first_read_is_tail_then_only_new_lines(self):
        log = self.root / "queue.log"
        log.write_text("".join(f"строка {n}\n" for n in range(1, 11)), encoding="utf-8")
        tail = state.LogTail(log, first_lines=3)
        self.assertEqual(tail.new_lines(), ["строка 8", "строка 9", "строка 10"])
        self.assertEqual(tail.new_lines(), [])
        with open(log, "a", encoding="utf-8") as f:
            f.write("Берём в работу: work\nнедо")
        self.assertEqual(tail.new_lines(), ["Берём в работу: work"])
        with open(log, "a", encoding="utf-8") as f:
            f.write("писано\n")
        self.assertEqual(tail.new_lines(), ["недописано"])

    def test_rotation_keeps_lines_without_duplicates(self):
        log = self.root / "queue.log"
        log.write_text("старая 1\n", encoding="utf-8")
        tail = state.LogTail(log)
        self.assertEqual(tail.new_lines(), ["старая 1"])
        with open(log, "a", encoding="utf-8") as f:
            f.write("старая 2\n")
        log.rename(self.root / "queue.log.1")   # так ротирует rotate_log.py
        log.write_text("новая 1\n", encoding="utf-8")
        self.assertEqual(tail.new_lines(), ["старая 2", "новая 1"])
        self.assertEqual(tail.new_lines(), [])

    def test_missing_log_is_empty(self):
        self.assertEqual(state.LogTail(self.root / "nope.log").new_lines(), [])


class StatsFileTest(ChangesRepo):
    def test_load_stats_from_active_or_archive(self):
        self.assertEqual(state.load_stats("none"), {"change": "none", "sessions": []})
        folder = self.change("done-one", archived=True)
        (folder / "stats.json").write_text('{"change": "done-one", "sessions": [], "outcome": "archived"}',
                                           encoding="utf-8")
        self.assertEqual(state.change_dir("done-one"), folder)
        self.assertEqual(state.load_stats("done-one")["outcome"], "archived")


if __name__ == "__main__":
    unittest.main()

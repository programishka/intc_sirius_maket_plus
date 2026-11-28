"""Тесты хука mark_reminder.py: напоминание отметить задачу, когда исполнитель ушёл вперёд.

Запуск из корня репозитория:
  ./venv/bin/python -m unittest discover openspec/queue_mode/tests
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "mark_reminder.py"


class MarkReminderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.tasks = self.root / "openspec/changes/x/tasks.md"
        self.tasks.parent.mkdir(parents=True)
        self.tasks.write_text("- [x] 1.1 готово\n- [ ] 1.2 дальше\n", encoding="utf-8")
        os.utime(self.tasks, (1, 1))

    def tearDown(self):
        self.tmp.cleanup()

    def touch(self, count, prefix=""):
        for i in range(count):
            path = self.root / prefix / f"f{i}.txt"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(i))

    def run_hook(self, change="x"):
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)}
        env.pop("OPENSPEC_CHANGE", None)
        if change:
            env["OPENSPEC_CHANGE"] = change
        return subprocess.run([sys.executable, str(HOOK)], env=env, capture_output=True,
                              text=True, check=True).stdout

    def test_reminds_after_limit(self):
        self.touch(10)
        context = json.loads(self.run_hook())["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Изменено 10 файлов", context)

    def test_silent_below_limit(self):
        self.touch(9)
        self.assertEqual(self.run_hook(), "")

    def test_fresh_mark_resets_count(self):
        self.touch(10)
        os.utime(self.tasks)   # исполнитель только что отметил задачу
        self.assertEqual(self.run_hook(), "")

    def test_change_files_and_logs_not_counted(self):
        self.touch(6, "openspec/changes/x/notes")
        self.touch(6, "logs")
        self.assertEqual(self.run_hook(), "")

    def test_silent_without_queue(self):
        self.touch(10)
        self.assertEqual(self.run_hook(change=None), "")

    def test_silent_when_all_tasks_marked(self):
        self.tasks.write_text("- [x] 1.1 готово\n", encoding="utf-8")
        os.utime(self.tasks, (1, 1))
        self.touch(10)
        self.assertEqual(self.run_hook(), "")


if __name__ == "__main__":
    unittest.main()

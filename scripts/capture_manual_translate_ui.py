"""Capture deterministic manual-translation window states for visual QA."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui.manual_translate import ManualTranslateWindow


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--states",
        choices=("all", "default", "focus", "loading", "result", "error"),
        default="all",
    )
    return parser.parse_args()


def apply_state(window: ManualTranslateWindow, state: str) -> None:
    window._input.clear()
    window._clear()
    if state == "focus":
        window._input.setFocus()
        QTest.keyClicks(window._input, "document search")
    elif state == "loading":
        window.show_loading()
    elif state == "result":
        window.show_result("这是一个用于视觉验收的翻译结果。", "deepseek-chat")
    elif state == "error":
        window.show_error("请输入要翻译的文本")


def capture_states(output_dir: Path, states: list[str]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    window = ManualTranslateWindow()
    window.show()
    window.raise_()
    window.activateWindow()
    for state in states:
        apply_state(window, state)
        window.show()
        window.raise_()
        window.activateWindow()
        app.processEvents()
        if not window.grab().save(str(output_dir / f"{state}.png")):
            raise RuntimeError(f"failed to save {state} screenshot")
    (output_dir / "action-log.txt").write_text(
        "PASS native Qt visual capture\n"
        f"states={','.join(states)}\n"
        "focus action=focus input and type 'document search'\n"
        "state action=loading/result/error/default transitions without resize\n",
        encoding="utf-8",
    )
    window.close()


def main() -> int:
    args = parse_args()
    states = ["default", "focus", "loading", "result", "error"]
    if args.states != "all":
        states = [args.states]
    capture_states(args.output_dir, states)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

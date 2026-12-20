"""Offline Windows config interop using synthetic keys and the old Python reader."""

import os
import subprocess
import tempfile
from pathlib import Path


def main():
    from core.config import Config
    from speech.doubao import SpeechOptions

    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        old = Config(base / "legacy.json")
        old.set("api_key", "example-deepseek")
        old.set_speech_options(SpeechOptions("example-speech", rate="+25%"))
        old.set("extra", "preserve")
        assert old.save()
        subprocess.run(
            [
                "cargo",
                "test",
                "--locked",
                "--manifest-path",
                "windows-rust/Cargo.toml",
                "config::tests::python_round_trip",
                "--",
                "--ignored",
                "--exact",
            ],
            env={**os.environ, "SHIYU_LEGACY_FIXTURE": directory},
            check=True,
        )
        assert (base / "rust.json").exists()
        restored = Config(base / "rust.json")
        assert restored.api_key == "example-deepseek"
        assert restored.speech_options().key == "second-speech"
        assert restored.speech_options().rate == "+25%"
        assert restored.get("popup.width") == 568
        assert restored.get("extra") == "preserve"
        print("Windows DPAPI Python -> Rust -> Python OK")


if __name__ == "__main__":
    main()

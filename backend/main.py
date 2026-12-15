"""DeepSeek Harness Kardia process entry point."""

from hanafubuki_extension import run_guest

from protocol.backend import Backend

if __name__ == "__main__":
    run_guest(Backend())

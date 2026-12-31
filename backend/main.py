"""DeepSeek Harness v2 entry point."""

from hanafubuki_sdk import HostClient

from protocol.backend import Backend
from protocol.transport import ProviderApp

if __name__ == "__main__":
    ProviderApp(HostClient.from_env(), Backend()).run()

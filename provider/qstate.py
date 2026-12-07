from typing import Any

from dify_plugin import ToolProvider


class QstateProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        # The tools are free and need no key, so there is nothing to check.
        pass

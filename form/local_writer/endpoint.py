"""자동 설정이 찾아볼 로컬 서버. 기본 포트가 아닐 때만 환경 변수로 알려 준다."""
from __future__ import annotations

import os


def endpoint() -> dict:
    """HWPX_LOCAL_API(openai 또는 ollama)와 HWPX_LOCAL_PORT를 LocalChat.auto·discover 인자로 바꾼다.

    둘 다 없으면 기본 포트(OpenAI 호환 8080, Ollama 11434)를 본다. 포트만 줄 수는 없다.
    주소는 언제나 127.0.0.1이다.
    """
    api = os.environ.get("HWPX_LOCAL_API", "").strip()
    port = os.environ.get("HWPX_LOCAL_PORT", "").strip()
    if not api and not port:
        return {}
    if api not in ("openai", "ollama") or (port and not (port.isascii() and port.isdecimal())):
        raise ValueError("HWPX_LOCAL_API는 openai 또는 ollama, HWPX_LOCAL_PORT는 숫자로 지정하세요. 포트만 줄 수는 없습니다.")
    return {"api": api, "port": int(port)} if port else {"api": api}

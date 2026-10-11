import math
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status

from project_orders.core.config import Settings, get_settings


class InMemoryRateLimiter:
    """Rate limit por chave (IP) com janela deslizante, em memória.

    Adequado para uma única instância. Com várias réplicas/workers cada
    processo teria seu próprio contador: aí troque por um backend
    compartilhado (ex.: Redis) mantendo esta mesma interface.
    """

    def __init__(
        self,
        *,
        max_requests: int,
        window_seconds: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> int:
        """Registra a requisição. Retorna 0 se permitida, ou os segundos até liberar."""
        now = self._clock()
        hits = self._hits[key]
        while hits and now - hits[0] >= self.window_seconds:
            hits.popleft()

        if len(hits) >= self.max_requests:
            return max(1, math.ceil(self.window_seconds - (now - hits[0])))

        hits.append(now)
        self._prune(now)
        return 0

    def _prune(self, now: float) -> None:
        # Evita crescimento ilimitado do dicionário com IPs que não voltam.
        if len(self._hits) < 10_000:
            return
        for key in [
            k for k, v in self._hits.items() if not v or now - v[-1] >= self.window_seconds
        ]:
            del self._hits[key]


def get_client_ip(request: Request, *, trust_proxy_headers: bool) -> str:
    if trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            # O proxy confiável acrescenta o IP real ao FIM da lista;
            # entradas anteriores podem ter sido forjadas pelo cliente.
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


async def enforce_rate_limit(
    request: Request,
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> None:
    """Dependency que aplica o rate limit. Roda antes da validação do corpo."""
    limiter: InMemoryRateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    if not settings.rate_limit_enabled or limiter is None:
        return

    ip = get_client_ip(request, trust_proxy_headers=settings.trust_proxy_headers)
    retry_after = limiter.check(ip)
    if retry_after:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )

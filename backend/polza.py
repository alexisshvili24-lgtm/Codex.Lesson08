"""Provider boundary. Stage 4 permits key metadata only; no model requests."""
from decimal import Decimal
import json
import time
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError, URLError

from .contracts import Cost
from .journal import error_location

KEY_URL = "https://polza.ai/api/v1/key"
MAX_RESPONSE = 65536
TIMEOUT = 8


class ProviderError(RuntimeError):
    def __init__(self, code, message, status=502):
        super().__init__(message)
        self.code, self.status = code, status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def key_transport(api_key):
    # Fixed HTTPS destination, standard certificate verification, no
    # redirects (in particular never forward Authorization to another host).
    req = Request(KEY_URL, headers={"Authorization": "Bearer " + api_key,
                                   "Accept": "application/json"}, method="GET")
    with build_opener(NoRedirect()).open(req, timeout=TIMEOUT) as response:
        raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ProviderError("PROVIDER_RESPONSE_INVALID", "Слишком большой ответ Polza.")
        try:
            return json.loads(raw, parse_float=Decimal, parse_int=Decimal,
                              parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        except (ValueError, UnicodeError, RecursionError):
            raise ProviderError("PROVIDER_RESPONSE_INVALID", "Некорректный JSON Polza.") from None


def money(value):
    # JSON numbers only, no float rounding, NaN, negative or huge values.
    if type(value) is int:
        value = Decimal(value)
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise ValueError("Invalid money")
    if len(value.as_tuple().digits) > 40 or abs(value.as_tuple().exponent) > 40:
        raise ValueError("Invalid precision")
    return format(value, "f")


class PolzaAdapter:
    provider = "polza"

    def __init__(self, journal, transport=None):
        self.journal = journal
        self.transport = transport if transport is not None else key_transport

    def check_key(self, context, api_key):
        start = time.monotonic()
        self.journal.write(level="INFO", component="provider", operation="polza.key", step="request",
                           context=context, result="started",
                           request={"method":"GET", "url":KEY_URL, "authorization":"[REDACTED]"},
                           next_action="send")
        error = None
        result = None
        try:
            raw = self.transport(api_key)
            if not isinstance(raw, dict):
                raise ValueError("Invalid key metadata")
            # Deliberately allowlist only numeric account metadata. The
            # provider label, creator ID, raw body/errors never enter logs/UI.
            result = {"usage_rub": money(raw["usage"])}
            for field in ("limit", "limit_remaining"):
                value = raw.get(field)
                result[field + "_rub"] = None if value is None else money(value)
        except HTTPError as exc:
            code = exc.code
            try:
                exc.close()
            finally:
                mapping = {401:("INVALID_KEY","Polza отклонила API-ключ."),
                           403:("KEY_FORBIDDEN","Доступ по ключу запрещён."),
                           402:("INSUFFICIENT_FUNDS","Недостаточно средств или исчерпан лимит."),
                           429:("RATE_LIMIT","Превышен лимит запросов Polza.")}
                name,message = mapping.get(code,("PROVIDER_HTTP_ERROR","Polza вернула ошибку HTTP."))
                error = ProviderError(name,message)
                error.http_status = code
        except (URLError, TimeoutError, OSError):
            error = ProviderError("PROVIDER_NETWORK","Не удалось подключиться к Polza.")
        except ProviderError as exc:
            error = exc
        except (KeyError, ValueError, TypeError, ArithmeticError):
            error = ProviderError("PROVIDER_RESPONSE_INVALID","Ответ Polza не соответствует контракту.")
        except Exception:
            error = ProviderError("PROVIDER_ERROR","Ошибка проверки подключения.")
        elapsed = round((time.monotonic()-start)*1000,3)
        self.journal.write(level="ERROR" if error else "INFO", component="provider",
                           operation="polza.key", step="response", context=context,
                           result="error" if error else "ok", duration_ms=elapsed,
                           response={"http_status":getattr(error,"http_status",None) if error else 200,
                                     "metadata":result, "omitted":"raw provider body and credential identifiers"},
                           error={"code":error.code,"source":"polza","last_step":"key_metadata"} if error else None,
                           next_action="inspect" if error else "complete",
                           cost=Cost("unknown",None,"key_metadata_no_model_generation"))
        if error:
            raise error
        return result

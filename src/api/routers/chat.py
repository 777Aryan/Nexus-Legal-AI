import logging

from groq import APIConnectionError, RateLimitError
from fastapi import APIRouter, HTTPException, Request, Response
from src.api.models.chat import ChatRequest, ChatResponse
from src.api.services.agent import get_agent_response, search_legal_cases

from src.api.services.chat_limits import ChatRateLimitExceeded, reserve_chat_request
from src.api.services.checkpoints import browser_thread_id
from src.api.services.groq_transport import (
    GroqConfigurationError, error_categories, is_hosted, log_groq_connectivity,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/chat",
    tags=["chat"],
)

@router.post("/", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest, request: Request, response: Response):
    command, separator, text = req.message.strip().partition(":")
    command = command.casefold()
    if separator and command in {"summarize locally", "search precedents locally"}:
        if not text.strip():
            raise HTTPException(status_code=422, detail="Provide text or a search topic after the colon.")
        if command == "search precedents locally":
            return ChatResponse(response=search_legal_cases.invoke(text.strip()))

        from src.api.services.local_onnx import T5_DIR, t5_generate

        if not (T5_DIR / "decoder.onnx").is_file():
            raise HTTPException(status_code=503, detail="The local T5 model is not installed.")
        summary = t5_generate(text)
        if not summary:
            raise HTTPException(status_code=422, detail="Local T5 returned an empty summary.")
        return ChatResponse(response=f"Local T5-small summary:\n\n{summary}")

    thread_id = browser_thread_id(request, response, req.session_id)
    if is_hosted():
        if len(req.message) > 24_000:
            raise HTTPException(413, detail="Chat messages may contain up to 24,000 characters.")
        try:
            reserve_chat_request(request)
        except ChatRateLimitExceeded as e:
            raise HTTPException(
                429, detail="Chat rate limit reached. Try again later.",
                headers={"Retry-After": str(e.retry_after)},
            ) from e
        except Exception as e:
            logger.error("Chat quota unavailable: %s", error_categories(e))
            raise HTTPException(503, detail="Chat is temporarily unavailable.") from e

    try:
        response_text = get_agent_response(req.message, thread_id)
        return ChatResponse(response=response_text)
    except GroqConfigurationError as e:
        logger.error("Chat configuration error: %s", e)
        raise HTTPException(503, detail="Chat service configuration is invalid.") from e
    except RateLimitError as e:
        logger.warning("Groq request was throttled.")
        retry_after = e.response.headers.get("retry-after", "")
        headers = {"Retry-After": retry_after} if retry_after.isascii() and retry_after.isdecimal() and len(retry_after) <= 5 else None
        raise HTTPException(429, detail="Chat provider usage limit reached. Try again later.", headers=headers) from e
    except Exception as e:
        logger.error("Chat processing failed: %s", error_categories(e))
        if is_hosted() and isinstance(e, APIConnectionError):
            log_groq_connectivity()
        raise HTTPException(502, detail="Chat service could not complete the request.") from e

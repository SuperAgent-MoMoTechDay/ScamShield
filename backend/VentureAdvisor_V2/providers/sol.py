from .common import completion, structured
from ..errors import V2Error
from ..prompts import read_prompt


async def generate(config, schema, purpose, context):
    if "sol" not in config.sol_model.lower() or not config.sol_base or not config.sol_key:
        raise V2Error(
            "sol_not_configured",
            "Cần cấu hình đúng mô hình Sol, base URL và OPENAI_API_KEY cho hai trợ lý.",
            503)

    async def call(messages):
        try:
            return await completion(
                config.sol_base, config.sol_key, config.sol_model, messages, config,
                token_field="max_completion_tokens", temperature=0.1,
            )
        except V2Error as exc:
            if exc.code == "provider_rejected" and "HTTP 400" in exc.message:
                return await completion(
                    config.sol_base, config.sol_key, config.sol_model, messages, config,
                    token_field="max_completion_tokens", temperature=None,
                )
            raise
    output, meta = await structured(call, schema,
                                    read_prompt("sol_base.md") + "\n\n" + purpose, context)
    return output.model_dump(), {"provider": "sol", **meta}

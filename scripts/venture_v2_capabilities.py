"""Opt-in synthetic provider checks. Never touches Firebase, projects or deployment."""
import argparse
import asyncio
import json
import selectors
from dataclasses import replace
from pathlib import Path
from dotenv import load_dotenv
from backend.VentureAdvisor_V2.config import settings
from backend.VentureAdvisor_V2.errors import V2Error
from backend.VentureAdvisor_V2.providers.common import completion
from backend.VentureAdvisor_V2.providers.deepseek import source_catalog


async def check():
    load_dotenv(Path(__file__).resolve().parents[1] / 'backend' / '.env')
    cfg = replace(settings(), timeout=40, max_tokens=1024)
    for name, base, key, model, web in (
        ('deepseek_search', cfg.deepseek_base, cfg.deepseek_key, cfg.deepseek_model, True),
        ('sol_json', cfg.sol_base, cfg.sol_key, cfg.sol_model, False),
    ):
        messages = [{'role': 'user', 'content': 'Find the official Python documentation website and cite its URL.'}] if web else [
            {'role': 'system', 'content': 'Return a JSON object with exactly one field: ok=true.'},
            {'role': 'user', 'content': 'Synthetic protocol test. No personal data.'}]
        try:
            content, message, meta = await completion(base, key, model, messages, cfg, web=web,
                                                      token_field='max_tokens' if web else 'max_completion_tokens')
            valid = len(source_catalog(message)) > 0 if web else json.loads(content).get('ok') is True
            print(json.dumps({'check': name, 'status': 'supported' if valid else 'inconclusive',
                              'requested_model': meta['requested_model'], 'returned_model': meta['returned_model'],
                              'usage': meta['usage'], 'duration_seconds': meta['duration_seconds'],
                              'sources': len(source_catalog(message)) if web else None}, ensure_ascii=False), flush=True)
        except V2Error as error:
            print(json.dumps({'check': name, 'status': 'unverified', 'code': error.code,
                              'requested_model': model}, ensure_ascii=False), flush=True)
        except (ValueError, AttributeError):
            print(json.dumps({'check': name, 'status': 'inconclusive', 'code': 'schema'}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--live',
        action='store_true',
        help='Send two tiny synthetic paid requests using configured credentials')
    if not parser.parse_args().live:
        parser.error('Use --live only when synthetic provider calls are authorized')

    class Policy(asyncio.DefaultEventLoopPolicy):
        def new_event_loop(self):
            loop = asyncio.SelectorEventLoop(selectors.SelectSelector())

            def tick():
                if not loop.is_closed():
                    loop.call_later(0.02, tick)
            loop.call_soon(tick)
            return loop
    asyncio.set_event_loop_policy(Policy())
    asyncio.run(check())

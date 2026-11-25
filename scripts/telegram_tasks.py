#!/usr/bin/env python3
"""Optional persistent Bot API receiver; run instead of another poller for bot."""
import os
import time
from jarvis.coding.telegram import BridgeClient, Receiver, TelegramBot


def main():
    client=BridgeClient(os.environ['JARVIS_CODING_ORIGIN'],os.environ['JARVIS_CODING_BRIDGE_KEY_FILE'],os.getenv('JARVIS_CODING_CA_FILE'))
    bot=TelegramBot(os.environ['TELEGRAM_BOT_TOKEN_FILE'])
    receiver=Receiver(os.environ['JARVIS_TELEGRAM_DATABASE'],client,bot)
    while True:
        try:
            for update in bot.updates(receiver.offset):receiver.accept(update)
            receiver.deliver()
        except KeyboardInterrupt:return
        except Exception:
            # No token-bearing URLs, credentials, user content or raw tracebacks.
            print('telegram_bridge_retry',flush=True);time.sleep(5)


if __name__=='__main__':main()

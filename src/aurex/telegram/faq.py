"""Static operator FAQ content."""


class FAQPageService:
    async def snapshot(self):
        return {
            "What is AUREX?": "A readiness-gated AI trading runtime for MT5.",
            "Demo vs Live": "Demo validates execution on a demo account. Live requires explicit confirmation.",
            "How strategies work": "Strategies only create proposals; central services approve or reject them.",
            "How AI scores": "AI scores supplied context and never places orders.",
            "How Risk protects": "Risk is the final authority before execution.",
            "Why monitoring mode is active": "A readiness gate failed or trading was not explicitly enabled.",
            "Credentials": "Secrets belong in SecretProvider/DPAPI, not profile files.",
            "Pause/Stop": "Use Telegram runtime controls or scripts/stop_runtime.ps1.",
        }

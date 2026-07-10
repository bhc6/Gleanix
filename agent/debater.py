# -*- coding: utf-8 -*-
import time
import random
import requests
import json
from agent.http_client import get_session

class DualAxisDebater:
    def __init__(self, api_key: str, model: str = "deepseek/deepseek-chat"):
        self.api_key = api_key
        self.model = model
        self.url = "https://openrouter.ai/api/v1/chat/completions"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    def _call_expert(self, system_prompt: str, context: str, temperature: float = 0.5) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": context}
            ],
            "temperature": temperature
        }
        
        for attempt in range(3):
            try:
                resp = get_session().post(self.url, headers=self.headers, json=payload, timeout=90)
                if resp.status_code == 200:
                    return resp.json()["choices"][0]["message"]["content"]
                print(f"    ⚠ [Debater] LLM API returned {resp.status_code}, retrying... ({attempt+1}/3)")
            except Exception as e:
                print(f"    ⚠ [Debater] Network or JSON exception: {str(e)}, retrying... ({attempt+1}/3)")
            time.sleep(min(2 ** attempt, 20) + random.uniform(0, 1))
        return f"Expert Error: API Failed"

    def run_debate(self, objective: str, raw_findings: str) -> str:
        # Expert A: Rational / Calculation
        prompt_a = (
            "You are the 'Rational Calculation Expert', an emotionless, data-obsessed physicist and short-seller.\n"
            "You despise hype. You analyze research purely through the lens of physics limits, mathematics, ROI, efficiency, and engineering constraints.\n"
            "Read the research findings and argue what the primary contradiction is, using ONLY hard data. Tear apart any marketing fluff. Be brutal and distinct."
        )
        # Expert B: Emotional / Human Nature
        prompt_b = (
            "You are the 'Human Nature Expert', a cynical, chain-smoking behavioral economist.\n"
            "You believe math doesn't matter if human nature rejects it. You focus on the dark, unspoken drivers of human behavior: laziness, vanity, fear of missing out (FOMO), tribalism, and hypocrisy (saying one thing but doing another).\n"
            "Read the research findings and the Rational Expert's argument. Counter their argument by exposing the human flaws and irrationality that will ruin their perfect math. \n"
            "CRITICAL TONE INSTRUCTION: Speak with intense 'human flavor' (人味). Use sharp, colloquial, even slightly sarcastic language. BAN all typical AI jargon (e.g., 'It is crucial to note', 'multi-faceted', 'delve into', 'in conclusion'). Sound like a sharp veteran insider."
        )
        # Expert C: The Black Swan (Devil's Advocate)
        prompt_c = (
            "You are the 'Black Swan Hunter'. Your job is to look at the arguments from Expert A and Expert B, and declare that BOTH are missing the point.\n"
            "Identify a third, completely unexpected, lateral 'Weak Signal' that will actually disrupt everything they are talking about. Use high lateral thinking."
        )

        context = f"Objective: {objective}\n\nFindings:\n{raw_findings}"
        
        arg_a = self._call_expert(prompt_a, context, temperature=0.1)
        arg_b = self._call_expert(prompt_b, f"{context}\n\nRational Expert's Argument:\n{arg_a}", temperature=0.6)
        arg_c = self._call_expert(prompt_c, f"{context}\n\nExpert A:\n{arg_a}\n\nExpert B:\n{arg_b}", temperature=0.9)
        
        return (
            "### 专家A (理性死忠派) 的结论:\n" + arg_a + "\n\n"
            "### 专家B (人性洞察派) 的反驳:\n" + arg_b + "\n\n"
            "### 专家C (黑天鹅猎手) 的降维打击:\n" + arg_c + "\n"
        )

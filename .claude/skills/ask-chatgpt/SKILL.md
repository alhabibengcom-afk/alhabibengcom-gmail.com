---
name: ask-chatgpt
description: Consult ChatGPT (OpenAI API) from inside Claude — for a second opinion, cross-checking a calculation or design, comparing answers, or when the user says "اسأل ChatGPT", "شوف رأي شات جي بي تي", "ask ChatGPT", "get GPT's opinion", or "compare with ChatGPT". Sends the question (and optional files) to OpenAI and returns ChatGPT's reply so Claude can compare it with its own analysis.
---

# Ask ChatGPT — ربط Claude بـ ChatGPT

Use the bundled script to send a question to ChatGPT through the OpenAI Responses API, then **compare** its answer with your own — don't just paste it back.

## Requirements
- `OPENAI_API_KEY` environment variable (from https://platform.openai.com/api-keys).
- Optional: `OPENAI_MODEL` (default `gpt-5`), `OPENAI_BASE_URL` (for Azure/proxies).
- Network access to `api.openai.com`.

If the key is missing, tell the user how to set it and stop. Never print or log the key.

## How to call

```bash
S=.claude/skills/ask-chatgpt/scripts/ask_chatgpt.py

python3 $S "السؤال هنا"                          # simple question
python3 $S -f calc.md -f loads.csv "راجع الحسابات"   # attach text files
python3 $S -e high "سؤال صعب"                     # more reasoning effort
python3 $S -c "طيب وضّح النقطة التانية"            # follow-up in same thread
cat notes.txt | python3 $S -                       # prompt from stdin
python3 $S -m gpt-5-mini "..."                     # pick another model
```

Run with a generous Bash timeout (up to 10 min) for `-e high`.

## Workflow
1. **Form your own answer first** so ChatGPT's reply doesn't anchor you.
2. Write a **self-contained** prompt: ChatGPT sees nothing from this conversation. Include the needed context, data, code/standard (e.g. ECP 203, ACI 318), and units (metric). Attach files with `-f` rather than pasting huge text.
3. Don't send secrets, credentials, or personal data. Ask the user first before sending confidential project documents to OpenAI.
4. Present the result as:
   - **رأي ChatGPT** — short summary of its answer.
   - **نقاط الاتفاق / Agreement**
   - **نقاط الخلاف / Disagreement** — for each, say who is right and why (verify numbers yourself).
   - **الخلاصة / Final recommendation**

## Errors
- `401` → invalid key. `429` → rate limit/quota; wait or check billing.
- `404 model` → set `-m` / `OPENAI_MODEL` to a model the account can use.
- Network/proxy refusal → the environment's network policy must allow `api.openai.com`.

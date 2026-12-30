SkillAsk is now an app for Windows, with Qwen inside. You can also use your own key. You say what you want built. It asks what you left out, one question at a time, then finds a skill that fits or writes one. **New: *Send to Claude*** opens Claude Code with your request, your answers and the skill filled in, and you press Enter. For another agent, copy the message.

**Install:** download `SkillAsk-Setup.exe` below and open it. Windows warns you, because we haven't paid for a signature: press **More info**, then **Run anyway**. `SHA256SUMS.txt` has the checksums.

- The first start downloads Qwen 3.5 4B, 2.7 GB, once, after asking you.
- Best with an NVIDIA, Radeon RX or Arc graphics card with 4 GB. We only tried an RTX 4050 laptop. Without such a card it uses the processor and is much slower.
- **Or use your own key** for OpenAI, Anthropic, Google Gemini, OpenRouter, Groq, Mistral or DeepSeek: under *Brain*. Then you don't need the download, but your request and answers go to that service and it charges you. We tried this with stand-ins that follow each service's documentation, not with a paid call.
- **New: *Sign in with OpenRouter*** under *Brain*, so you don't have to paste a key. Tried with a stand-in, not with a real account.
- With Qwen, what you type stays on your computer. Earlier jobs are kept there too, and you can delete them.
- Windows 10 (version 1809) or 11, 64-bit.

This is a first version. We haven't measured yet whether its questions or the skills it writes lead to better programs. [Tell us what breaks](https://github.com/Ayush1222222/skillask/issues).

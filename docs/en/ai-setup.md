# AI setup and choosing models

Open Settings, AI provider. Choose a provider, enter its base URL, type the model name your account supports, and add your API key. The preset fills only the endpoint. Model names are not filled in because they change often.

Supported wire formats are Anthropic Messages and OpenAI-compatible Chat Completions. This covers OpenAI, DeepSeek, OpenRouter, GLM, Nara, Ollama, LM Studio, and custom endpoints.

Keys are encrypted at rest, never echoed by the API, and redacted from logs. If the service cannot be reached, the error says blocked or unreachable. If credentials are rejected, the error says the key is invalid or lacks permission.

In offline mode, all hosted AI calls are skipped.

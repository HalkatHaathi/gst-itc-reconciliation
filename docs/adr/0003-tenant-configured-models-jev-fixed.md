# 0003 Tenant-configured LLMs; Jev is the only fixed model

The strong, small and vision model slots are set per tenant: provider, API key, optional base URL, model name. Providers can be Anthropic, OpenAI, OpenRouter or any compatible endpoint. Jev (typed System 1 decisions) is called through the deployer's OpenRouter key and is not tenant-configurable. Embeddings (bge-m3) are local.

Why: customers have their own provider contracts and data rules, and a deployment engineer should adapt to them, not the reverse. Consequences: keys encrypted at rest and write-only; base URLs checked against server-side request forgery; a capability check at save time (structured output, image input); results record which slot and model version produced them.

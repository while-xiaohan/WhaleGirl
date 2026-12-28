'use strict';

const MODEL_FAMILIES = [
  ['openaiReasoning', /^(gpt-5|gpt5|o[134](?:-|$)|chatgpt)/],
  ['claude', /^claude/],
  // glm-5.3 与 glm-5.3-flash 都是 thinking-only（智谱对 thinking:{type:"disabled"} 回 400 / 1210），
  // 只能靠 reasoning_effort 降档，所以 flash 也算 glm53 族。
  ['glm53', /(^|[/-])glm-5\.3/],
  ['glm', /(^|[/-])glm/],
  ['deepseek', /(^|[/-])deepseek/],
  ['qwen', /(^|[/-])qwen/],
  ['hunyuan', /(^|[/-])hy\d/],
  ['kimi', /(^|[/-])kimi/],
  ['minimax', /(^|[/-])minimax/],
  ['thinkingDisabled', /(^|[/-])(mimo|longcat)/],
  ['noThinking', /(^|[/-])step-/],
  ['gemini', /^(gemini|grok)/],
];

function resolveModelCapabilities(model) {
  const name = String(model || '').toLowerCase();
  const match = MODEL_FAMILIES.find(([, pattern]) => pattern.test(name));
  const thinkingFamily = match ? match[0] : null;
  const openAIReasoning = thinkingFamily === 'openaiReasoning';
  // Kimi K3 系列（kimi-k3.1-pro / kimi-k3）只接受 temperature=1：
  // 发 0.95 直接 400「invalid temperature: only 1 is allowed for this model」。
  // 干脆不传 temperature，让月之暗面用默认值（=1）。
  const kimi = thinkingFamily === 'kimi';
  return {
    thinkingFamily,
    maxTokensField: openAIReasoning ? 'max_completion_tokens' : 'max_tokens',
    supportsTemperature: !openAIReasoning && !kimi,
    supportsFrequencyPenalty: !openAIReasoning,
    supportsPresencePenalty: !openAIReasoning,
  };
}

function normalizeTemperature(value, { safe = false, provider = '' } = {}) {
  const fallback = safe ? 0.7 : 0.95;
  const configured = typeof value === 'number' && Number.isFinite(value) ? value : fallback;
  const retryTemperature = safe && configured === 0 ? fallback : configured;
  const ceiling = safe ? 0.7 : 2;
  const temperature = Math.max(0, Math.min(ceiling, retryTemperature));
  return provider === 'zhipu' ? Math.min(temperature, 0.99) : temperature;
}

module.exports = { resolveModelCapabilities, normalizeTemperature };

import type { EpisodeConfig } from './types';

type Cognition = EpisodeConfig['cognition'];

export default function ReasoningSettings({ cognition, onChange }: {
  cognition: Cognition;
  onChange: (cognition: Cognition) => void;
}) {
  if (cognition.provider === 'scripted') return null;
  const local = cognition.provider === 'ollama';
  const supported = local || /^(gpt-[56]|o[134])/.test(cognition.model);
  const effort = cognition.reasoning_effort ?? 'none';
  function select(value: string) {
    const reasoning_effort = value as NonNullable<Cognition['reasoning_effort']>;
    onChange({ ...cognition, reasoning_effort,
      max_output_tokens: reasoning_effort === 'none' ? cognition.max_output_tokens
        : Math.max(cognition.max_output_tokens, 4096) });
  }
  return <>
    <label className="field">{local ? 'Model thinking' : 'Reasoning effort'}
      <select aria-label={local ? 'Model thinking' : 'Reasoning effort'}
        value={local && effort !== 'none' ? 'medium' : effort}
        onChange={e => select(e.target.value)}>
        <option value="none">Off</option>
        {local ? <option value="medium">On</option> : <>
          <option value="low" disabled={!supported}>Low</option>
          <option value="medium" disabled={!supported}>Medium</option>
          <option value="high" disabled={!supported}>High</option>
        </>}
      </select>
    </label>
    <p className="field-hint">{!supported ? 'Choose a reasoning-capable model to enable this setting.'
      : local ? 'Requires a thinking-capable Ollama model. Enabling raises the output allowance to at least 4,096 tokens.'
      : 'Enabling raises the output allowance to at least 4,096 tokens. Reasoning and the final answer share this allowance and are billed as output.'}</p>
  </>;
}

import { useEffect, useState } from 'react';
import { api } from './api';

type Choice = { id: string; label: string };
type Props = {
  provider: 'ollama' | 'openai';
  value: string;
  onChange: (value: string) => void;
};

export default function ModelSelect({ provider, value, onChange }: Props) {
  const [result, setResult] = useState<{ provider: string; models: Choice[] } | null>(null);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let current = true;
    setResult(null);
    setError('');
    api<{ models: Choice[] }>(`/models?provider=${provider}`).then(
      response => { if (current) setResult({ provider, models: response.models }); },
      reason => { if (current) setError(reason instanceof Error ? reason.message : String(reason)); },
    );
    return () => { current = false; };
  }, [provider, attempt]);
  const models = result?.provider === provider ? result.models : [];
  const loading = !error && result?.provider !== provider;
  const saved = value && !models.some(model => model.id === value);
  const label = provider === 'ollama' ? 'Installed Ollama model' : 'OpenAI model';
  return <>
    <label className="field">{label}
      <select aria-label={label} value={value} onChange={e => onChange(e.target.value)}>
        <option value="">{loading ? 'Loading models…' : 'Choose a model'}</option>
        {saved && <option value={value}>{value} · saved selection</option>}
        {models.map(model => <option key={model.id} value={model.id}>{model.label}</option>)}
      </select>
    </label>
    {error && <p className="field-hint" role="alert">{error}</p>}
    {!loading && !error && !models.length && <p className="field-hint">No installed models found.</p>}
    {provider === 'openai' && <p className="field-hint">Availability depends on your OpenAI account.</p>}
    <button type="button" className="text-button" disabled={loading} onClick={() => setAttempt(n => n + 1)}>Refresh models</button>
  </>;
}

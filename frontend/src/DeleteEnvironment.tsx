import { useEffect, useRef, useState } from 'react';
import { Trash2 } from 'lucide-react';
import { api } from './api';
import type { Run } from './types';

export default function DeleteEnvironment({ run, onClose, onDeleted }: {
  run: Run;
  onClose: () => void;
  onDeleted: (id: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
  }, []);

  async function remove() {
    setBusy(true);
    setError('');
    try {
      await api(`/runs/${run.id}`, 'DELETE');
      dialog.current?.close();
      onDeleted(run.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Couldn’t delete this environment.');
      setBusy(false);
    }
  }

  return <dialog ref={dialog} className="saved-configuration delete-environment" aria-labelledby="delete-environment-title" aria-describedby="delete-environment-description"
    onClose={onClose} onCancel={event => { if (busy) event.preventDefault(); }}>
    <header className="saved-configuration-header">
      <div>
        <h2 id="delete-environment-title">Delete environment?</h2>
        <p>{run.name} · {run.tick} ticks</p>
      </div>
    </header>
    <div className="saved-configuration-body">
      <p id="delete-environment-description">The run, its configuration, and its replay will move to local trash and disappear from Saved runs.</p>
      {error && <p className="delete-environment-error" role="alert">{error}</p>}
      <div className="delete-environment-actions">
        <button className="secondary" disabled={busy} onClick={() => dialog.current?.close()}>Cancel</button>
        <button className="danger-button" disabled={busy} onClick={remove}>
          <Trash2 size={16} aria-hidden="true"/>{busy ? 'Deleting…' : 'Delete environment'}
        </button>
      </div>
    </div>
  </dialog>;
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch('/api' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
  if (!response.ok) {
    const failure = await response.json().catch(() => null);
    throw new Error(failure?.detail ? requestError(failure.detail) : `Request failed (HTTP ${response.status})`);
  }
  try {
    return await response.json() as T;
  } catch {
    throw new Error('The server returned an unreadable response.');
  }
}
export function downloadJson(value: unknown, name: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }));
  const link = document.createElement('a'); link.href = url; link.download = name; link.click(); URL.revokeObjectURL(url);
}
import {requestError} from './language';

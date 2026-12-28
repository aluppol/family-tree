import { getJson } from './client';
import type { Viewer } from './types';

export function fetchViewer(): Promise<Viewer> {
  return getJson<Viewer>('/api/me/');
}

import type { ReactElement } from 'react';
import { Outlet } from 'react-router';
import { NotFoundView } from '../shell/NotFoundPage';
import { useTreeIdOrNull } from './useTreeId';

export function TreeRoute(): ReactElement {
  const treeId = useTreeIdOrNull();
  return treeId === null ? <NotFoundView treeId={null} /> : <Outlet />;
}

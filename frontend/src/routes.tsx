import { Navigate, type RouteObject } from 'react-router';
import { LoadingState } from './design/components';
import { TreeRoute } from './features/family-tree/TreeRoute';
import { AppLayout } from './features/shell/AppLayout';
import { NotFoundPage } from './features/shell/NotFoundPage';
import { RouteErrorPage } from './features/shell/RouteErrorPage';
import { adoptJoinTokenFromAddress } from './lib/joinToken';
import { HOME_PATH } from './routePaths';

const RETIRED_PATHS = ['tree/:personId', 'tower/:personId', 'people/*', 'transfer'];

export function createAppRoutes(): RouteObject[] {
  return [
    {
      Component: AppLayout,
      children: [
        {
          ErrorBoundary: RouteErrorPage,
          HydrateFallback: LoadingState,
          children: [
            { index: true, lazy: { Component: async () => (await import('./features/home/HomePage')).HomePage } },
            { path: 'trees', lazy: { Component: async () => (await import('./features/family-trees/FamilyTreesPage')).FamilyTreesPage } },
            { path: 'trees/:treeId', Component: TreeRoute, children: treePageRoutes() },
            { path: 'join', lazy: { Component: async () => (await import('./features/join/JoinPage')).JoinPage } },
            { path: 'join/:token', loader: adoptJoinTokenFromAddress },
            ...RETIRED_PATHS.map((path) => ({ path, element: <Navigate replace to={HOME_PATH} /> })),
            { path: '*', Component: NotFoundPage },
          ],
        },
      ],
    },
  ];
}

function treePageRoutes(): RouteObject[] {
  return [
    { index: true, lazy: { Component: async () => (await import('./features/home/TreeHomePage')).TreeHomePage } },
    { path: 'tower/:personId', lazy: { Component: async () => (await import('./features/tower/TowerPage')).TowerPage } },
    { path: 'cards/:personId', lazy: { Component: async () => (await import('./features/chart/ChartPage')).ChartPage } },
    { path: 'people', lazy: { Component: async () => (await import('./features/people/PeopleListPage')).PeopleListPage } },
    { path: 'people/new', lazy: { Component: async () => (await import('./features/person-form/NewPersonPage')).NewPersonPage } },
    { path: 'people/:personId', lazy: { Component: async () => (await import('./features/person/PersonProfilePage')).PersonProfilePage } },
    { path: 'people/:personId/edit', lazy: { Component: async () => (await import('./features/person-form/EditPersonPage')).EditPersonPage } },
    { path: 'transfer', lazy: { Component: async () => (await import('./features/transfer/TransferPage')).TransferPage } },
    { path: 'settings', lazy: { Component: async () => (await import('./features/tree-settings/TreeSettingsPage')).TreeSettingsPage } },
  ];
}

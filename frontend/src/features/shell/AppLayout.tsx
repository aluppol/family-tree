import { type ReactElement, useRef } from 'react';
import { Outlet, ScrollRestoration, useLocation, useNavigation } from 'react-router';
import { useFamilyTreeOverview } from '../family-tree/familyTreeQueries';
import { useTreeIdOrNull } from '../family-tree/useTreeId';
import { useViewer } from '../viewer/viewerQueries';
import { ShellView } from './ShellView';
import { useFocusOnNavigation } from './useFocusOnNavigation';
import { useMobileMenu } from './useMobileMenu';

export function AppLayout(): ReactElement {
  const viewer = useViewer();
  const treeId = useTreeIdOrNull();
  const familyTreeOverview = useFamilyTreeOverview(treeId);
  const { pathname } = useLocation();
  const { menu, menuButtonRef } = useMobileMenu(pathname);
  const mainRef = useRef<HTMLElement>(null);
  const isNavigating = useNavigation().state !== 'idle';
  useFocusOnNavigation(pathname, mainRef);
  return (
    <ShellView
      viewerName={viewer.data?.display_name ?? null}
      treeId={treeId}
      treeName={familyTreeOverview.data?.name ?? null}
      isSandbox={familyTreeOverview.data?.is_sandbox ?? false}
      menu={menu}
      menuButtonRef={menuButtonRef}
      mainRef={mainRef}
      isNavigating={isNavigating}
    >
      <ScrollRestoration />
      <Outlet />
    </ShellView>
  );
}

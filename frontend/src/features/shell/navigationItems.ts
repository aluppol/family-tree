import type { IconName } from '../../design/components';
import type { TextKey } from '../../i18n/catalogue';
import { peoplePath, transferPath, treeHomePath, treeSettingsPath } from '../../routePaths';

export interface NavigationItem {
  labelKey: TextKey;
  path: string;
  icon: IconName;
  isActiveAt: (pathname: string) => boolean;
}

const TREE_VIEW_SEGMENTS = ['tower', 'cards'];

export function navigationItems(treeId: number): NavigationItem[] {
  return [
    {
      labelKey: 'shell.treeLink',
      path: treeHomePath(treeId),
      icon: 'tree',
      isActiveAt: (pathname) => pathname === treeHomePath(treeId) || TREE_VIEW_SEGMENTS.some((segment) => pathname.startsWith(`${treeHomePath(treeId)}/${segment}/`)),
    },
    {
      labelKey: 'shell.peopleLink',
      path: peoplePath(treeId),
      icon: 'people',
      isActiveAt: (pathname) => pathname === peoplePath(treeId) || pathname.startsWith(`${peoplePath(treeId)}/`),
    },
    { labelKey: 'shell.transferLink', path: transferPath(treeId), icon: 'transfer', isActiveAt: (pathname) => pathname === transferPath(treeId) },
    { labelKey: 'shell.treeSettingsLink', path: treeSettingsPath(treeId), icon: 'settings', isActiveAt: (pathname) => pathname === treeSettingsPath(treeId) },
  ];
}

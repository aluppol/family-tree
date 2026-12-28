import type { ReactElement, RefObject } from 'react';
import { Link } from 'react-router';
import { Button, Icon } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { FAMILY_TREES_PATH, HOME_PATH, SIGN_OUT_PATH } from '../../routePaths';
import { BrandMark } from './BrandMark';
import { LanguageSwitcher } from './LanguageSwitcher';
import { navigationItems } from './navigationItems';
import styles from './Shell.module.scss';

const MENU_ID = 'site-menu';

export interface MenuState {
  pathname: string;
  isOpen: boolean;
  onToggle: () => void;
  onNavigate: () => void;
}

export interface SiteHeaderProps {
  viewerName: string | null;
  treeId: number | null;
  treeName: string | null;
  menu: MenuState;
  menuButtonRef: RefObject<HTMLButtonElement | null>;
}

export function SiteHeader({ viewerName, treeId, treeName, menu, menuButtonRef }: SiteHeaderProps): ReactElement {
  const t = useT();
  return (
    <header className={styles.header}>
      <div className={styles.headerBar}>
        {treeName === null ? <SiteBrand onNavigate={menu.onNavigate} /> : <TreeBrand treeName={treeName} onNavigate={menu.onNavigate} />}
        <Button ref={menuButtonRef} variant="ghost" className={styles.menuButton} aria-expanded={menu.isOpen} aria-controls={MENU_ID} onClick={menu.onToggle}>
          <Icon name={menu.isOpen ? 'close' : 'menu'} />
          {t('shell.menu')}
        </Button>
        <div id={MENU_ID} className={styles.menu} data-open={menu.isOpen}>
          {treeId !== null && <MainNavigation treeId={treeId} pathname={menu.pathname} onNavigate={menu.onNavigate} />}
          <AccountLinks viewerName={viewerName} />
        </div>
        <LanguageSwitcher />
      </div>
    </header>
  );
}

function SiteBrand({ onNavigate }: { onNavigate: () => void }): ReactElement {
  const t = useT();
  return (
    <Link to={HOME_PATH} className={styles.brand} onClick={onNavigate}>
      <BrandMark />
      <span className={styles.brandName}>{t('app.name')}</span>
    </Link>
  );
}

function TreeBrand({ treeName, onNavigate }: { treeName: string; onNavigate: () => void }): ReactElement {
  const t = useT();
  return (
    <div className={styles.treeBrand}>
      <Link to={HOME_PATH} className={styles.brand} aria-label={t('app.name')} onClick={onNavigate}>
        <BrandMark />
      </Link>
      <Link to={FAMILY_TREES_PATH} className={styles.treeName} onClick={onNavigate}>
        {treeName}
      </Link>
    </div>
  );
}

function MainNavigation({ treeId, pathname, onNavigate }: { treeId: number } & Pick<MenuState, 'pathname' | 'onNavigate'>): ReactElement {
  const t = useT();
  return (
    <nav aria-label={t('shell.mainNavigation')}>
      <ul className={styles.navigationList}>
        {navigationItems(treeId).map((navigationItem) => (
          <li key={navigationItem.path}>
            <Link to={navigationItem.path} className={styles.navigationLink} aria-current={navigationItem.isActiveAt(pathname) ? 'page' : undefined} onClick={onNavigate}>
              <Icon name={navigationItem.icon} />
              {t(navigationItem.labelKey)}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function AccountLinks({ viewerName }: { viewerName: string | null }): ReactElement {
  const t = useT();
  return (
    <div className={styles.account}>
      {viewerName !== null && (
        <span className={styles.viewerName}>
          <Icon name="person" />
          <span>{viewerName}</span>
        </span>
      )}
      <a href={SIGN_OUT_PATH} className={styles.signOut}>
        <Icon name="signOut" />
        {t('shell.signOut')}
      </a>
    </div>
  );
}

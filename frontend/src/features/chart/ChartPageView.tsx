import { type ReactElement, useMemo } from 'react';
import { Link } from 'react-router';
import { photoUrl } from '../../api/photos';
import { Banner, ButtonLink, Icon, LoadingState, PageContainer, PageHeader } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { cardsPath, profilePath } from '../../routePaths';
import { ViewSwitch } from '../tree-views/ViewSwitch';
import styles from './ChartPage.module.scss';
import { ChartView } from './ChartView';
import type { HourglassLayout } from './layout/types';
import type { ChartLinks } from './PersonNode';

export interface ChartPageViewProps {
  treeId: number;
  personId: number;
  focusName: string | undefined;
  layout: HourglassLayout | undefined;
  onNavigate: (href: string) => void;
}

export function ChartPageView({ treeId, personId, focusName, layout, onNavigate }: ChartPageViewProps): ReactElement {
  const t = useT();
  const links = useMemo(() => chartLinksOf(treeId), [treeId]);
  return (
    <PageContainer>
      <PageHeader
        title={focusName ?? t('chart.title')}
        description={focusName === undefined ? undefined : t('chart.title')}
        actions={
          <>
            <ViewSwitch treeId={treeId} personId={personId} current="cards" />
            <ProfileLink treeId={treeId} personId={personId} />
          </>
        }
      />
      {layout === undefined ? (
        <LoadingState label={t('chart.loading')} />
      ) : (
        <>
          {layout.nodes.length === 1 && <LonePersonHint treeId={treeId} personId={personId} />}
          <ChartView layout={layout} label={focusName === undefined ? t('chart.title') : t('chart.titleOf', { name: focusName })} links={links} onNavigate={onNavigate} />
        </>
      )}
    </PageContainer>
  );
}

function ProfileLink({ treeId, personId }: { treeId: number; personId: number }): ReactElement {
  const t = useT();
  return (
    <ButtonLink to={profilePath(treeId, personId)}>
      <Icon name="person" />
      {t('common.profile')}
    </ButtonLink>
  );
}

function LonePersonHint({ treeId, personId }: { treeId: number; personId: number }): ReactElement {
  const t = useT();
  return (
    <div className={styles.hint}>
      <Banner>
        {t('chart.lonePerson')} <Link to={profilePath(treeId, personId)}>{t('chart.lonePersonLink')}</Link>.
      </Banner>
    </div>
  );
}

function chartLinksOf(treeId: number): ChartLinks {
  return {
    profile: (personId) => profilePath(treeId, personId),
    cards: (personId) => cardsPath(treeId, personId),
    photo: (personId) => photoUrl(treeId, personId),
  };
}
